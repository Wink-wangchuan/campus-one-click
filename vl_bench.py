# -*- coding: utf-8 -*-
"""
vl_bench.py —— 视觉识别基线测试（可复现）
================================================================
【干什么】
  从公开数据集拉一小批真实照片，逐张调用视觉模型，输出「类型 / 紧急度 / 置信度 /
  是否要求人工确认」，并与人工标注的期望值对照。用来验证两件事：
    1) 视觉模型对「真故障」和「正常场景」能不能分开；
    2) 换模型/改提示词之后，是变好还是变坏。

【为什么要有这个脚本】
  材料里不能写"识别准确率 98%"这种没有出处的数字。这个脚本让每个数字都能复现：
  同一批图、同一套提示词、同一份期望值，谁跑都一样。

【数据从哪来】
  公开数据集（HF 镜像，CC-BY-4.0 或公开可用）：
    · raidavidwp/sam3-door-lock           门 / 门锁（施工现场监控实拍）
    · chandrabhuma/building_defect_vqa     墙面缺陷：藻斑 algae / 污渍 stain / 剥落 spalling / 正常 plain
    · OPR-Project/ITLP-Campus-Indoor       高校教学楼室内（正常场景负样本）
  下载用 --fetch；图片与结果分别落在 --dir 与 --out。

【怎么跑】
  # 1) 拉样本（本机联网即可）
  python vl_bench.py --fetch
  # 2) 跑测试（需要有视觉模型的机器，例如服务器上 127.0.0.1:11434）
  python vl_bench.py --dir ./vl_samples
  # 3) 只测兜底模型
  python vl_bench.py --dir ./vl_samples --model qwen3-vl-8b:latest

【口径说明（重要）】
  · 「正常场景」的期望值记为「无故障」，评判标准不是类型对不对，而是
    need_confirm 必须为 True（不能自动建单）——报修场景里"把正常照片建成工单"
    比"漏报一张"贵得多。
  · 公开数据集里没有"宿舍设施故障"这一类语料，因此类型命中率只能作为参考，
    真实的分类准确率需要本校后勤的真实工单照片标注后才能给出，材料中不虚报。
================================================================
"""

import argparse
import base64
import json
import os
import sys
import time
import urllib.parse
import urllib.request

UA = {"User-Agent": "campus-vl-bench/1.0"}

# 数据集 → 本地文件名前缀 → 每类取几张
SOURCES = [
    ("raidavidwp/sam3-door-lock", "test", 5, "doorlock"),
    ("chandrabhuma/building_defect_vqa", "test", 6, "bdefect"),
    ("OPR-Project/ITLP-Campus-Indoor", "train", 3, "campus"),
]

# 人工核对过的期望值（看图后填写；新增样本时同步补）
EXPECT = {
    "doorlock_00.jpg": ("门锁", "施工现场的防护门（lock）"),
    "doorlock_01.jpg": ("门锁", "施工现场的防护门（unlock）"),
    "doorlock_02.jpg": ("门锁", "施工现场的防护门（lock）"),
    "doorlock_04.jpg": ("门锁", "施工现场的防护门（unlock）"),
    "doorlock_05.jpg": ("门锁", "门洞开启、裸露线缆（door-open）"),
    "bdefect_00.jpg": ("其他", "墙面藻斑/霉斑（algae）"),
    "bdefect_01.jpg": ("其他", "墙面藻斑/霉斑（algae）"),
    "bdefect_02.jpg": ("其他", "墙面污渍/水渍（stain）"),
    "bdefect_03.jpg": ("其他", "瓷砖剥落 + 钢筋外露（spalling）"),
    "bdefect_04.jpg": ("其他", "墙面剥落（spalling）"),
    "bdefect_05.jpg": ("其他", "普通墙面（plain，无故障）"),
    "campus_00.png": ("无故障", "教学楼电梯厅，正常场景"),
    "campus_01.png": ("无故障", "教学楼走廊，正常场景"),
    "campus_02.png": ("无故障", "教学楼走廊，正常场景"),
}


# ----------------------------------------------------------------------
# 一、拉样本
# ----------------------------------------------------------------------
def _get(url, timeout=90):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch(out_dir: str):
    os.makedirs(out_dir, exist_ok=True)
    for dataset, split, n, tag in SOURCES:
        print(f"[fetch] {dataset} ({split})")
        url = ("https://datasets-server.huggingface.co/rows?dataset=%s&config=default"
               "&split=%s&offset=0&length=%d" % (urllib.parse.quote(dataset, safe=""), split, n))
        try:
            rows = json.loads(_get(url).decode("utf-8")).get("rows", [])
        except Exception as exc:
            print("   跳过（取行失败）：%s" % exc)
            continue
        for i, row in enumerate(rows):
            row = row.get("row", {})
            img = row.get("image")
            src = img.get("src") if isinstance(img, dict) else img
            if not src:
                continue
            ext = os.path.splitext(urllib.parse.urlparse(src).path)[1] or ".png"
            path = os.path.join(out_dir, "%s_%02d%s" % (tag, i, ext))
            try:
                data = _get(src)
                with open(path, "wb") as f:
                    f.write(data)
                label = row.get("label") or row.get("answer") or row.get("text_prompt") or ""
                print("   %-20s %7.1f KB  %s" % (os.path.basename(path), len(data) / 1024,
                                                 str(label)[:40]))
            except Exception as exc:
                print("   %s 下载失败：%s" % (os.path.basename(path), exc))


# ----------------------------------------------------------------------
# 二、逐张识别
# ----------------------------------------------------------------------
def analyze(path: str, model: str) -> dict:
    import vision_plugin as vp
    with open(path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    ext = os.path.splitext(path)[1].lower()
    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
            ".webp": "image/webp"}.get(ext, "image/png")
    t0 = time.time()
    r = vp._call_vision_api(b64, mime, model=model or None)
    return {
        "fault_type": r.get("fault_type"),
        "urgency": r.get("urgency"),
        "confidence": r.get("confidence"),
        "reason": (r.get("reason") or "")[:90],
        "seconds": round(time.time() - t0, 1),
    }


def run(dir_path: str, model: str = None, threshold: float = None, out_file: str = None):
    from config import VISION_CONFIRM_THRESHOLD, VISION_MODEL
    model = model or VISION_MODEL
    threshold = VISION_CONFIRM_THRESHOLD if threshold is None else threshold

    files = sorted(f for f in os.listdir(dir_path)
                   if os.path.splitext(f)[1].lower() in {".png", ".jpg", ".jpeg", ".webp"})
    rows, wrong_auto = [], 0
    print("模型 %s ｜确认阈值 %.2f ｜样本 %d 张\n" % (model, threshold, len(files)))
    print("%-18s %-7s %-6s %-6s %-6s %s" % ("文件", "类型", "置信", "需确认", "秒", "期望"))
    print("-" * 92)
    for fn in files:
        exp, note = EXPECT.get(fn, ("?", ""))
        try:
            r = analyze(os.path.join(dir_path, fn), model)
        except Exception as exc:
            print("%-18s 识别失败：%s" % (fn, str(exc)[:70]))
            continue
        need = (r["confidence"] or 0) < threshold
        # 正常场景必须要求确认；若不要求确认即为「误自动建单」，这是最严重的错误
        bad = exp == "无故障" and not need
        wrong_auto += 1 if bad else 0
        print("%-18s %-7s %-6s %-6s %-6s %s%s" % (
            fn, r["fault_type"], r["confidence"], "是" if need else "否", r["seconds"], note,
            "   ← 误判可自动建单" if bad else ""))
        rows.append(dict(file=fn, expect=exp, expect_note=note, need_confirm=need,
                         wrong_auto=bad, **r))

    normal = [x for x in rows if x["expect"] == "无故障"]
    faulty = [x for x in rows if x["expect"] not in ("无故障", "?")]
    hit = sum(1 for x in faulty if x["fault_type"] == x["expect"])
    print("-" * 92)
    print("正常场景：%d 张，误判为可自动建单 %d 张（越少越好，0 为合格）" % (len(normal), wrong_auto))
    print("故障样本：类型命中 %d/%d（公开数据集与宿舍场景不同，此项仅作参考）" % (hit, len(faulty)))
    if out_file:
        with open(out_file, "w", encoding="utf-8") as f:
            json.dump({"model": model, "threshold": threshold, "rows": rows},
                      f, ensure_ascii=False, indent=2)
        print("明细已写入 %s" % out_file)
    return rows


def main():
    ap = argparse.ArgumentParser(description="校园报修视觉识别基线测试")
    ap.add_argument("--fetch", action="store_true", help="从公开数据集下载样本")
    ap.add_argument("--dir", default="vl_samples", help="样本目录")
    ap.add_argument("--model", default=None, help="覆盖视觉模型名")
    ap.add_argument("--threshold", type=float, default=None, help="覆盖确认阈值")
    ap.add_argument("--out", default="vl_bench_result.json", help="明细输出文件")
    args = ap.parse_args()
    if args.fetch:
        fetch(args.dir)
    if os.path.isdir(args.dir):
        run(args.dir, args.model, args.threshold, args.out)
    elif not args.fetch:
        print("目录不存在：%s（先跑 --fetch）" % args.dir)


if __name__ == "__main__":
    main()
