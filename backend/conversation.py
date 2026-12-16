"""会话仅保留事项名和资格字段，不缓存原话、照片或模型回复。"""
import re
import time
import uuid
from threading import RLock

from decision import extract_profile
from workflow import detect_intent
from dialogue import without_greeting

TOPICS = ("国家励志奖学金", "国家奖学金", "国家助学金", "助学贷款", "转专业", "毕业",
          "奖学金", "资助", "在读证明", "成绩单", "校园卡", "图书馆", "请假", "场地预约", "宿舍调换")
POLICY = TOPICS[:8]
ALIASES = {"国奖": "国家奖学金", "国励": "国家励志奖学金", "励志奖学金": "国家励志奖学金", "助学金": "国家助学金",
           "生源地贷款": "助学贷款", "一卡通": "校园卡", "换宿舍": "宿舍调换"}
FOLLOW = re.compile(
    r"^(?:我(?:可以申请|能申请|能拿|符合)|那(?:么)?[，, ]*(?:我|要|能|需|还|怎么|可以|几|什|有|多|呢|这个|是|去|在|如果|如何|加急|节假日|周末|研究生)"
    r"|还要|还需|需要哪些|能拿吗|符合吗|它|这个|该项|申请它|怎么办理|需要什么|多久|在哪里|在哪办|要带|能否|可以"
    r"|英文版|中文版|要什么|如何办理|具体|怎么申请|材料|办理|再算|改成|更正|补充|多少钱|有几档|几天|谁审批|能申请吗|还有|能办吗|要多久)"
)
TTL = 900
_lock = RLock()
_sessions = {}
_turns = {}
_active = {}
_LIMIT = 512


def _expire(cache, lifetime):
    cutoff = time.monotonic() - lifetime
    for key in list(cache):
        if cache[key][0] < cutoff:
            del cache[key]


def _save(cache, key, value):
    cache.pop(key, None)
    if len(cache) >= _LIMIT:
        cache.pop(next(iter(cache)))
    cache[key] = (time.monotonic(), value)


def read(key):
    with _lock:
        _expire(_sessions, TTL)
        return _sessions.get(key, (None, {}))[1]


def start_turn(key):
    with _lock:
        _expire(_turns, TTL)
        turn = uuid.uuid4().hex
        _save(_turns, key, turn)
        return turn, read(key)


def save(key, state, turn=None):
    with _lock:
        if turn and _turns.get(key, (None, None))[1] != turn:
            return
        _turns.pop(key, None)
        if key and state.get("topic"):
            _save(_sessions, key, state)
        else:
            _sessions.pop(key, None)


def topic_of(text):
    found = []
    for word in sorted((*TOPICS, *ALIASES), key=len, reverse=True):
        if word in text:
            found.append(ALIASES.get(word, word))
            text = text.replace(word, "")
    choices = set(found)
    if len(choices) > 1 and choices <= set(POLICY[:2]):
        return "奖学金"
    if len(choices) > 1:
        return ""
    return found[0] if found else ""


# 整句匹配，带节假日、加急等额外限定的追问仍交给运行时。
_SHORTCUTS = {
    "在读证明": (r"(?:要|需要|得)?(?:多久|几天|多少天)(?:才?能)?(?:拿到|办好|开好|开出来|出证)?", "在读证明最快多久能拿到"),
    "宿舍调换": (r"(?:要|需要|得)?(?:多久|几天)(?:才?能)?(?:办好|办完)?", "宿舍调换一般多久办完"),
    "场地预约": (r"(?:要|需要)?提前(?:几天|多久)(?:提交|申请)?", "场地预约要提前几天提交"),
    "成绩单": (r"(?:每学期)?(?:可以)?免费(?:打印)?几份", "成绩单每学期免费几份"),
    "国家奖学金": (r"(?:一年|每年)?(?:是|有|发|能拿)?多少钱", "国家奖学金一年多少钱"),
    "国家励志奖学金": (r"(?:一年|每年)?(?:是|有|发|能拿)?多少钱", "国家励志奖学金一年多少钱"),
    "校园卡": (r"(?:要)?怎么挂失", "校园卡丢了怎么挂失"),
}


def shortcut(topic, q):
    if topic not in _SHORTCUTS:
        return ""
    pattern, question = _SHORTCUTS[topic]
    core = re.sub(r"^(?:那(?:么)?[，, ]*)?(?:一般)?", "", q).rstrip("呢呀吗啊?？。 ")
    return question if re.fullmatch(pattern, core) else ""


_ASPECTS = {
    "金额": r"多少钱|金额|几档|多少元|发多少|资助标准",
    "材料": r"材料|带什么|交什么",
    "时长": r"多久|几天|多长时间",
}
_AID = {"国家奖学金", "国家励志奖学金", "国家助学金"}
_DOCUMENTS = {"在读证明", "成绩单", "校园卡"}


def _switch_topic(q, previous):
    """跨事项只复用明确的提问角度，不传递资格字段或云会话。"""
    match = re.fullmatch(r"(?:那(?:么)?|换成)?[，, ]*(国奖|国励|励志|国家奖学金|国家励志奖学金|励志奖学金|助学金|国家助学金|在读证明|成绩单|校园卡|一卡通)(?:呢|呐|咋样)[?？。 ]*", q)
    if not match:
        return None
    word = match[1]
    topic = "国家励志奖学金" if word == "励志" else ALIASES.get(word, word)
    aspect = previous.get("aspect")
    pair = {previous.get("topic"), topic}
    if len(pair) != 2 or not (pair <= _AID or pair <= _DOCUMENTS):
        return None
    if aspect == "金额" and pair <= _AID:
        query = "本校国家助学金每学期多少钱" if topic == "国家助学金" else topic + "一年多少钱"
    elif aspect == "材料":
        query = topic + "需要哪些材料？"
    elif aspect == "时长" and pair <= _DOCUMENTS:
        query = topic + "办理需要多久？"
    else:
        return None
    return query, {}, {"topic": topic, "aspect": aspect, "expanded": query}, ""


def resolve(question, profile, previous, fast=False):
    """只续接明确的同一事项。对资格追问合并结构化条件，本轮更正优先。"""
    q = without_greeting(question)
    if not profile:
        switched = _switch_topic(q, previous)
        if switched:
            return switched
    result = _resolve(q, profile, previous, fast)
    aspects = [name for name, pattern in _ASPECTS.items() if re.search(pattern, q)]
    if result[2].get("topic") and len(aspects) == 1:
        result[2]["aspect"] = aspects[0]
    return result


def _resolve(q, profile, previous, fast):
    raw_intent = detect_intent(q)["intent"]
    if raw_intent in ("query_ticket", "repair") or re.search("换个话题|重新开始|不沿用|忘记之前", q):
        return q, profile, {}, ""
    topic = topic_of(q)
    old = previous.get("topic", "")
    stated = extract_profile(q)
    short = shortcut(old, q) if old and not topic else ""
    if fast and short and not profile:
        return short, {}, {"topic": old, "fields": previous.get("fields", {})}, old
    # 寒暄不接到上个事项里。材料和时限的省略追问仍需补齐主题。
    if raw_intent == "dialogue" and not FOLLOW.search(q):
        return q, profile, {}, ""
    continuation = bool(short) or bool(FOLLOW.search(q)) or bool(stated) or bool(profile)
    if not topic and old and continuation and not any(k in q for k in (*TOPICS, *ALIASES)):
        topic = old
    if not topic:
        return q, profile, {}, ""
    same = topic == old
    conditions = dict(previous.get("fields", {})) if same else {}
    inherited = same and (topic not in q or bool(conditions))
    query = q
    decision = raw_intent == "decision" or re.search("能申请吗|可以申请吗|能拿吗|符合吗|能否申请|能申请国奖", q)
    if topic in POLICY and (decision or profile or (same and (stated or re.search("再算|可以吗", q)))):
        conditions.update(stated)
        conditions.update(profile)
        if raw_intent != "decision" or topic not in q:
            query = f"我符合条件申请{topic}吗？{q}"
        return query, conditions, {"topic": topic, "fields": conditions}, topic if inherited else ""
    if same and topic not in q:
        query = f"关于{topic}，{q}"
    return query, profile, {"topic": topic, "fields": conditions}, topic if inherited else ""


_LABELS = {"主控路由": "分配助手", "意图识别节点": "识别诉求", "安全审核节点": "核对服务范围",
           "知识库节点": "检索校内指南", "大模型节点": "生成回答", "决策节点": "逐条核对资格",
           "指南直答": "匹配指南原文", "资助标准核对": "核对资助标准", "MCP 办事引导": "匹配办理清单",
           "图像理解节点": "分析图片", "插件节点": "处理业务请求", "安全回复节点": "说明服务边界",
           "兜底节点": "提供咨询渠道", "确认节点": "等待人工核对", "消息节点": "整理回答"}


def begin(key):
    events = []
    with _lock:
        _expire(_active, 300)
        if key:
            _save(_active, key, {"steps": events, "text": "", "first_ms": None})

    running = {}

    def observe(name, ms, error=False):
        if name not in _LABELS:
            return
        with _lock:
            if ms is None:
                running[name] = {"label": _LABELS[name], "status": "running"}
                events.append(running[name])
            elif name in running:
                running.pop(name).update(status="failed" if error else "done", ms=round(ms, 1))

    return events, observe


def progress(key):
    with _lock:
        _expire(_active, 300)
        data = _active.get(key, (None, {}))[1]
        return [dict(step) for step in data.get("steps", [])]


def append(key, text):
    with _lock:
        if key not in _active:
            return
        start, data = _active[key]
        if data["first_ms"] is None:
            data["first_ms"] = round(1000 * (time.monotonic() - start))
        data["text"] = (data["text"] + text)[:3200]


def snapshot(key):
    with _lock:
        steps = progress(key)
        data = _active.get(key, (None, {}))[1]
        text = data.get("text", "")
        # 只发布完整句子，避免拆分匿名替换词及展示半句政策金额。
        boundary = max(text.rfind(mark) for mark in "。！？\n")
        return {"steps": steps, "text": text[:boundary + 1], "first_ms": data.get("first_ms")}


def finish(key):
    with _lock:
        _active.pop(key, None)
