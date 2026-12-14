# -*- coding: utf-8 -*-
"""
vision_plugin.py —— 图像理解插件（"能看"这一层的入口）
================================================================
【这个文件干什么】
把"一张故障照片"变成结构化信息：故障类型 + 紧急程度 + 置信度。
这是"拍照即报修"的第一步，也是本作品与普通问答机器人最大的区别。

【两种后端，诚实降级】
  1) vision_api：配置了视觉模型（华为云 MaaS / 任何 OpenAI 兼容的视觉接口）时，
     把图片转成 base64 发过去，让模型输出 JSON。
  2) manual（降级）：没有配模型时，**不假装识别成功**——
     而是从用户文字描述里做关键词猜测，给出低置信度，并要求用户确认后再建单。
     理由：报修场景里"识别错了直接建单"比"多问一句"代价大得多（错派单、白跑一趟）。

【在 AgentArts 上怎么对应】
  官方最佳实践里有《搭建图像理解工作流》和《使用API调用图像理解工作流》——
  在平台上这一层直接换成"图像理解节点/工作流"，本文件就是它的本地替身。
================================================================
"""

import base64
import json
import os
import re
import urllib.request
import uuid

# ---------- 视觉模型配置（没配就走降级路径） ----------
# 凭据来源：环境变量 VISION_* 优先；没设就去加密保险箱取（keybox.py，密文存本机，不落明文）。
# 也就是说：把 key 用 `python keybox.py set VISION_API_KEY` 存一次，这里就能直接用，
# 项目目录里不会出现任何明文密钥。
from config import (VISION_BASE_URL, VISION_API_KEY, VISION_KEY_SOURCE, VISION_MODEL,  # noqa: E402
                    VISION_FALLBACK_MODEL, VISION_CONFIRM_THRESHOLD)

# 请求身份（网关路由要求，见下面 _call_vision_api 的注释）
USER_AGENT = os.environ.get("VISION_USER_AGENT",
                            "campus-agent/1.0 (campus-repair vision, OpenAI-compatible)")
SESSION_ID = os.environ.get("VISION_SESSION_ID") or ("campus-agent-" + uuid.uuid4().hex[:16])

_MIME_BY_EXT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                ".webp": "image/webp", ".gif": "image/gif", ".bmp": "image/bmp"}

# 故障分类与紧急度规则（与知识库的分类保持一致，方便检索自助方案）
FAULT_TYPES = ["水电", "网络", "空调", "门锁", "家具", "其他"]
URGENT_TYPES = ["水电", "门锁"]          # 漏水/断电/门锁故障属于紧急，需要 2 小时内上门
URGENT_KEYWORDS = ["漏水", "断电", "没电", "跳闸", "水管", "门锁", "打不开", "爆管"]

# 关键词 → 故障类型（降级路径用；也是视觉模型不可用时的兜底）
KEYWORD_MAP = {
    "水电": ["水", "漏水", "水管", "断电", "没电", "跳闸", "插座", "灯", "热水", "水龙头"],
    "网络": ["网", "wifi", "WiFi", "网络", "断网", "网线", "路由器"],
    "空调": ["空调", "制冷", "不制冷", "风扇", "滴水"],
    "门锁": ["门锁", "锁", "打不开", "钥匙"],
    "家具": ["床", "桌", "椅", "柜", "门", "窗", "衣柜"],
}


def _guess_from_text(text: str) -> tuple:
    """从文字描述里猜故障类型。返回 (类型, 命中的关键词列表)。"""
    hits = {}
    for ftype, words in KEYWORD_MAP.items():
        got = [w for w in words if w in text]
        if got:
            hits[ftype] = got
    if not hits:
        return "其他", []
    # 命中关键词最多的类型胜出
    best = max(hits.items(), key=lambda kv: len(kv[1]))
    return best[0], best[1]


def _parse_json_reply(text: str) -> dict:
    """
    从模型回复里取出 JSON。为什么要单独写：
      · 有的模型（如 deepseek-v4-pro-qwen3.5-9b）会把结果包在 ```json ... ``` 里；
      · 有的会在 JSON 前后加一句解释；
      · 原先用贪婪匹配 r"\\{.*\\}"，一旦回复里出现两个花括号块就会把中间内容一起吞掉。
    这里先剥代码块，再逐个候选块尝试解析，全失败才报错。
    """
    body = re.sub(r"```(?:json)?", "", text).replace("```", "")
    for m in re.finditer(r"\{.*?\}", body, re.S):
        try:
            return json.loads(m.group(0))
        except Exception:
            continue
    # 退一步：模型输出了嵌套结构时，按首尾花括号整体解析
    start, end = body.find("{"), body.rfind("}")
    if start != -1 and end > start:
        return json.loads(body[start:end + 1])
    raise RuntimeError(f"视觉模型没有返回 JSON：{text[:120]}")


def _call_vision_api(image_b64: str, mime: str = "image/png", model: str = None) -> dict:
    """
    调用 OpenAI 兼容的视觉接口。提示词要求模型输出**严格的 JSON**，
    这样后面的工作流才能稳定解析（结构化输出是让大模型"可用"的关键技巧）。

    model 为空时用主模型（VISION_MODEL）；失败回退时传入 VISION_FALLBACK_MODEL。

    请求头里那两个"身份"字段是给云端网关用的，本地 Ollama 会忽略它们，留着无副作用：
      · User-Agent —— OpenCode Go 的文档明确要求客户端用**自己的名字**表明身份，
        不要用通用 HTTP 库名。默认的 Python-urllib UA 会被它前面的 Cloudflare
        直接拦掉（HTTP 403 / error code 1010），看起来像"密钥不对"，其实是挡请求。
      · x-opencode-session —— 同一个会话要带稳定的 ID，对方据此做路由与提示缓存。
        本进程内生成一次、全程复用（可用环境变量覆盖，便于多实例区分）。
    """
    prompt = (
        "你是校园设施故障识别助手。先判断这张照片里**是否存在需要后勤维修的设施损坏**，再判断：\n"
        "1) 故障类型，只能从这些里选一个：水电/网络/空调/门锁/家具/其他\n"
        "2) 紧急程度：紧急（漏水、断电、门锁打不开）或一般\n"
        "3) 置信度：0~1 之间的小数\n"
        "4) 判断依据：用一句简洁的中文描述照片中可见的设备、部位和故障现象，"
        "可直接作为报修描述。不要编造原因、位置、人员、联系方式或维修建议。\n\n"
        "【重要】置信度表示「照片中确实存在需要维修的设施故障」的把握：\n"
        "· 照片里看不到任何需要维修的损坏（如正常走廊、电梯厅、干净墙面、施工画面、"
        "仅有人的场景、纯色或空白图），无论画面内容多丰富，fault_type 一律填「其他」，"
        "confidence 必须低于 0.2；\n"
        "· 只有画面中能明确指出损坏部位（裂缝、渗水、脱落、破损、裸露、堵塞、打不开等）时，"
        "confidence 才可以给到 0.6 以上；\n"
        "· 只拍到设备或房间本身、却看不出损坏的，也按「无故障」处理。\n\n"
        '只输出 JSON，格式：{"fault_type":"...","urgency":"...","confidence":0.0,"reason":"..."}'
    )
    payload = {
        "model": model or VISION_MODEL,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{image_b64}"}},
            ],
        }],
        "temperature": 0.1,
        "stream": False,
    }
    req = urllib.request.Request(
        VISION_BASE_URL.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + (VISION_API_KEY or "ollama"),
                 "User-Agent": USER_AGENT,
                 "x-opencode-session": SESSION_ID},
        method="POST",
    )
    # Java 代理限时 120 秒，为备用模型和上传预留时间。
    with urllib.request.urlopen(req, timeout=50) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    text = data["choices"][0]["message"]["content"]
    result = _parse_json_reply(text)
    confidence = float(result["confidence"])
    if (isinstance(result["confidence"], bool) or not 0 <= confidence <= 1
            or result.get("fault_type") not in FAULT_TYPES
            or result.get("urgency") not in ("一般", "紧急")
            or not isinstance(result.get("reason"), str) or not result["reason"].strip()):
        raise ValueError("视觉模型返回的故障信息不完整")
    result["confidence"] = confidence
    result["reason"] = result["reason"].strip()[:500]
    return result


def analyze_fault_image(image_path: str = "", hint_text: str = "") -> dict:
    """
    图像理解主入口。返回结构：
      {
        "backend":     "vision_api" | "manual"      用了哪条路径
        "fault_type":  "水电" 等
        "urgency":     "紧急" | "一般"
        "confidence":  0~1
        "need_confirm":True/False                    是否需要用户确认后才建单
        "reason":      判断依据（给用户看的，透明）
      }
    判定"要不要用户确认"的规则：置信度低于 0.6 就要确认——宁可多问一句，不要错派单。
    """
    text = hint_text or ""
    # 文件名有时也带线索（比如 IMG_漏水_3号宿舍楼.jpg），一并纳入关键词判断
    if image_path:
        text += " " + os.path.basename(image_path)

    unavailable = "not_configured"
    # ---------- 路径一：有视觉模型 ----------
    if VISION_API_KEY and VISION_BASE_URL and VISION_MODEL and image_path and os.path.exists(image_path):
        try:
            with open(image_path, "rb") as f:
                b64 = base64.b64encode(f.read()).decode("ascii")
            # 按扩展名给对 MIME：jpg 说成 jpeg 有些网关会报错（原来写死 image/jpeg）
            mime = _MIME_BY_EXT.get(os.path.splitext(image_path)[1].lower(), "image/png")
            model_used = VISION_MODEL
            try:
                r = _call_vision_api(b64, mime)
            except Exception as first_err:
                # 主模型失败 → 用兜底模型再试一次（例如主模型超时、输出无法解析）
                if not VISION_FALLBACK_MODEL or VISION_FALLBACK_MODEL == VISION_MODEL:
                    raise
                model_used = VISION_FALLBACK_MODEL + "（主模型失败后兜底）"
                try:
                    r = _call_vision_api(b64, mime, model=VISION_FALLBACK_MODEL)
                except Exception:
                    raise first_err
            conf = float(r.get("confidence", 0.5))
            ftype = r.get("fault_type", "其他")
            return {
                "backend": "vision_api",
                "model": model_used,
                "fault_type": ftype if ftype in FAULT_TYPES else "其他",
                "urgency": r.get("urgency") or ("紧急" if ftype in URGENT_TYPES else "一般"),
                "confidence": conf,
                "need_confirm": conf < VISION_CONFIRM_THRESHOLD,
                "reason": r.get("reason", ""),
            }
        except Exception:
            unavailable = "model_error"

    # ---------- 路径二：降级 —— 关键词猜测 + 必须人工确认 ----------
    ftype, hits = _guess_from_text(text)
    urgent = any(w in text for w in URGENT_KEYWORDS) or ftype in URGENT_TYPES
    conf = _FORCE_CONFIDENCE if _FORCE_CONFIDENCE is not None else (0.35 if hits else 0.2)
    return {
        "backend": "manual",
        "fallback_reason": unavailable,
        "model": "",
        "fault_type": ftype,
        "urgency": "紧急" if urgent else "一般",
        "confidence": conf,
        "need_confirm": conf < VISION_CONFIRM_THRESHOLD,
        "reason": (f"根据描述中的关键词「{'、'.join(hits)}」初步判断为{ftype}"
                   if hits else "没有识别到明确线索，需要你确认"),
    }


# ----------------------------------------------------------------------
# 测试/演示辅助：强制指定置信度
# ----------------------------------------------------------------------
# 【仅用于本地演示与测试】设置后，降级路径会使用指定置信度，
# 用来演示"高置信度 → 自动建单"这条路径（因为降级路径默认置信度低，走的是确认分支）。
# 真实环境请接入视觉模型（VISION_API_KEY / VISION_BASE_URL / VISION_MODEL），不要用这个开关。
_FORCE_CONFIDENCE = None


def set_force_confidence(value: float = None):
    """设置强制置信度（None 表示恢复正常行为）。"""
    global _FORCE_CONFIDENCE
    _FORCE_CONFIDENCE = value


def vision_backend_desc() -> str:
    """给观测面板/README 用：说明当前走的是哪条路径（含密钥来源）。"""
    if VISION_API_KEY and VISION_BASE_URL and VISION_MODEL:
        local = "，本地推理不出内网" if "127.0.0.1" in VISION_BASE_URL or "localhost" in VISION_BASE_URL else ""
        fb = f"；兜底 {VISION_FALLBACK_MODEL}" if VISION_FALLBACK_MODEL else ""
        return f"视觉模型：{VISION_MODEL}（{VISION_BASE_URL}{local}{fb}）"
    return "视觉模型：未接入（拍照后走『人工确认』降级路径）"
