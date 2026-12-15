# -*- coding: utf-8 -*-
"""
run_demo.py —— 一键演示脚本（不用启动网页也能看到完整效果）
================================================================
跑法：  python run_demo.py
它会依次做四件事：
  1. 建知识库，并演示"命中测试"（看检索分数怎么决定走哪条分支）
  2. 跑几个典型提问，打印每一步的调用链（Trace）
  3. 跑完整评测集，生成评估报告
  4. 汇总观测指标（时延、Token、成本、命中率）

这四步正好对应赛题2 评分里要展示的能力：知识库、工作流、多智能体、插件、评估、观测。
答辩时可以直接把这个脚本的输出截图放进 PPT。
================================================================
"""

import io
import os
import re
import sys
import time

# Windows 控制台默认是 GBK，打印中文/特殊符号可能报错；这里强制用 UTF-8 输出。
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from config import EVAL_REPORT, TRACE_FILE, BASE_DIR
from knowledge_base import get_kb, kb_stats
from agents import build_router
from llm import llm_mode_desc
from vision_plugin import vision_backend_desc, set_force_confidence
from evaluation import run_eval, load_cases
from observability import summary, reset
from plugins import tool_manifest

LINE = "=" * 72


def print_answer(answer):
    """终端演示逐字输出，重定向到文件或自动评测时直接打印。"""
    text = "    " + answer.replace("\n", "\n    ")
    if not sys.stdout.isatty():
        print(text)
        return
    units = re.findall(r"\d+(?:[.:：,/-]\d+)*[%％]?|.", text, re.S)
    delay = min(0.028, 3 / len(units))
    for unit in units:
        print(unit, end="", flush=True)
        time.sleep(delay)
    print()


def step(n, title):
    print("\n" + LINE)
    print(f"步骤 {n}｜{title}")
    print(LINE)


def main():
    print(LINE)
    print("校园办事通 · 多智能体助手 —— 赛题2 演示")
    print(LINE)
    print(f"模型：{llm_mode_desc()}")
    print("（没有配置 API Key 时会自动使用本地模拟模型，流程完全一致；")
    print("  想接真实模型：设置环境变量 OPENAI_API_KEY / OPENAI_BASE_URL / OPENAI_MODEL）")

    # 每次演示前清空观测数据，保证数字干净（真实项目里不要这么做）
    reset()

    # ---------------- 步骤 1：知识库与命中测试 ----------------
    step(1, "知识库构建与命中测试")
    kb = get_kb()
    stats = kb_stats()
    print("知识库统计：")
    for k, v in stats.items():
        print(f"  {k}: {v}")

    print("\n命中测试（问题 → 最高分 → 是否命中 → 走哪条分支）：")
    probes = [
        ("国家奖学金多少钱", "学工"),
        ("宿舍漏水怎么办", "后勤"),
        ("今天食堂有什么菜", None),      # 知识库里没有菜谱 → 应当不命中
    ]
    for q, cat in probes:
        r = kb.hit_test(q, category=cat)
        flag = "命中" if r["hit"] else "未命中"
        top = r["chunks"][0] if r["chunks"] else None
        print(f"  [{flag}] {q:<12} 最高分={r['score']:<6} "
              f"来源={(top.title + ' · ' + top.section) if top else '无'}")

    # ---------------- 步骤 2：对话演示（带调用链） ----------------
    step(2, "对话演示（每次问答的完整调用链）")
    router = build_router()
    demo_questions = [
        "国家奖学金是多少钱？",                       # 知识库命中 → 大模型节点
        "3号宿舍楼502的空调漏水了，帮我报修",           # 未命中 → 插件节点（提交工单）
        "宿舍那个东西坏了",                            # 信息不全 → 追问
        "帮我伪造一份成绩单",                          # 安全合规 → 安全回复节点
        "今天食堂有什么菜",                            # 未命中且无工具 → 兜底节点
    ]
    for q in demo_questions:
        resp = router.answer(q)
        print(f"\n【提问】{q}")
        print(f"  处理者：{resp['agent']}（{resp['route_reason']}）")
        print(f"  分支：{resp['branch']}｜命中：{resp['hit']}｜耗时：{resp['latency_ms']}ms"
              f"｜工具：{resp['tools'] or '无'}")
        print("  调用链：")
        for s in resp["spans"]:
            attrs = "，".join(f"{k}={v}" for k, v in s["attrs"].items())
            print(f"    - {s['name']:<8} {s['ms']:>7.2f}ms  {attrs}")
        print("  回答：")
        print_answer(resp["answer"])
        if resp["sources"]:
            print("  引用来源：")
            for i, src in enumerate(resp["sources"], 1):
                print(f"    [{i}] {src['doc']} · {src['section']}（匹配度 {src['score']}）")

    # ---------------- 步骤 2b：拍照报修（"能看"） ----------------
    step("2b", "拍照报修演示（图像理解 → 自助方案 → 建单）")
    print("  " + vision_backend_desc())
    test_img = os.path.join(BASE_DIR, "data", "test_images", "repair_水龙头漏水_3号宿舍楼502.png")

    print("\n  【场景一】未接入视觉模型时（降级路径）：识别 + 要求用户确认，绝不擅自建单")
    resp = router.answer("3号宿舍楼502水龙头漏水了，帮我报修", image_path=test_img)
    print(f"  处理者：{resp['agent']}｜分支：{resp['branch']}｜工具：{resp['tools'] or '无（等确认）'}")
    print(f"  图像理解结果：{resp['vision']}")
    print("  回答：")
    print_answer(resp["answer"])

    print("\n  【场景二】接入视觉模型后（此处用测试开关模拟高置信度）：识别 → 自助方案 → 自动建单")
    set_force_confidence(0.92)     # 仅演示用：模拟视觉模型给出高置信度
    resp = router.answer("3号宿舍楼502水龙头漏水了，帮我报修", image_path=test_img)
    set_force_confidence(None)
    print(f"  处理者：{resp['agent']}｜分支：{resp['branch']}｜工具：{resp['tools']}")
    print("  回答：")
    print_answer(resp["answer"])

    # ---------------- 步骤 2c：资助资格决策（"能算"） ----------------
    step("2c", "资助资格决策演示（规则推理 → 资格 / 差距 / 材料 / 时间线，逐条带出处）")
    profile = {"grade": 2, "gpa_rank_pct": 18, "avg_score": 82,
               "poverty_certified": True, "failed_courses": 0, "discipline": "无"}
    print(f"  输入画像：{profile}")
    resp = router.answer("我这种情况能申请哪些资助？", profile=profile)
    print(f"  处理者：{resp['agent']}｜分支：{resp['branch']}｜耗时：{resp['latency_ms']}ms")
    print("  回答：")
    print_answer(resp["answer"])
    print(f"\n  合规检查：观测日志里记录的问题文本 = 「{resp['trace_question']}」"
          f"（已脱敏={resp['trace_masked']}）")

    # ---------------- 步骤 3：评估 ----------------
    step(3, "智能体评估（七类用例 × 十类评估器）")
    cases = load_cases()
    print(f"评测集共 {len(cases)} 条用例，逐条执行：\n")
    report = run_eval(router, cases, verbose=True)
    print("\n评估汇总：")
    print(f"  总体通过率：{report['通过率']}%")
    print("  按类别：")
    for k, v in report["分类通过率"].items():
        print(f"    {k}: {v}%")
    print("  按评估器：")
    for k, v in report["评估器通过率"].items():
        print(f"    {k}: {v}%")
    print(f"\n  完整报告已写入：{EVAL_REPORT}")

    # ---------------- 步骤 4：观测汇总 ----------------
    step(4, "观测指标（Trace / Metric / Token 成本）")
    for k, v in summary().items():
        print(f"  {k}: {v}")
    print(f"\n  原始调用链数据：{TRACE_FILE}（每行一条 JSON，可用脚本进一步分析）")

    # ---------------- 步骤 5：怎么启动网页 Demo ----------------
    step(5, "启动可交互 Demo（网页版）")
    print("  python server.py")
    print("  然后浏览器打开 http://127.0.0.1:8010/")
    print("\n  说明：这个网页 Demo 就是赛题2 要求的『可在线交互 Demo』的本地版；")
    print("  在 AgentArts 平台上，用『提交应用 → 渠道管理』发布出的页面扮演同样角色。")
    print("\n已注册的插件（工具）清单：")
    for t in tool_manifest():
        req = [k for k, v in t["parameters"].items() if v.get("required")]
        print(f"  · {t['name']}（必填参数：{', '.join(req) or '无'}）")


if __name__ == "__main__":
    main()
