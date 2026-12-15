# -*- coding: utf-8 -*-
"""
workflow.py —— 工作流（把节点串成一条能跑的链路）
================================================================
【这个文件干什么】
把"回答问题"这件事拆成一个个节点，按顺序执行，并在中途根据条件分支。
这正是 AgentArts 控制台里"工作流"的画法——你在平台上拖的每一个节点，
在这里都有一个同名的实现，方便对照学习。

【节点对照表（本地代码 <-> AgentArts 控制台）】
  开始节点        ->  StartNode          接收用户输入，做预处理
  意图识别节点    ->  IntentNode         判断用户想干什么（咨询 / 报修 / 查工单）
  知识库节点      ->  RetrieveNode       在知识库里检索（带分类过滤）
  判断节点        ->  JudgeNode          命中？决定走哪条分支
  大模型节点      ->  LLMNode            把"问题 + 检索结果"交给模型生成回答
  插件节点        ->  ToolNode           调用工具（提交工单 / 查工单进度）
  兜底节点        ->  FallbackNode       没命中又没有工具可用时的转人工话术
  消息节点        ->  MessageNode        组织最终输出（回答 + 引用 + 工单卡片）
  变量聚合节点    ->  AggregateNode      把散落在各处的变量收成一个结果对象

【为什么要这么拆】
1) 可观测：每个节点一个 span，能看到时间花在哪一步（官方"观测"能力）；
2) 可评估：能针对节点做断言，比如"该调用工具的时候有没有调用"；
3) 可维护：改一个节点不影响别的节点——这就是官方文档说的"工作流编排"价值。
================================================================
"""

import re
from dataclasses import dataclass

import guide_answers
import dialogue
from knowledge_base import get_kb
from plugins import call_tool, TOOLS
from config import HIT_THRESHOLD, LLM_MODE
from vision_plugin import analyze_fault_image          # 图像理解（"能看"）
from mcp_client import call_tool as call_mcp, ToolUnavailable
from config import SCHOOL_DIR, DATA_DIR
from agentarts.campus_mcp.campus_public.lookup import lookup as lookup_faq
from decision import decide as run_decision            # 政策规则推理（"能算"）


# ----------------------------------------------------------------------
# 一、节点与工作流框架
# ----------------------------------------------------------------------
@dataclass
class Node:
    """一个工作流节点。condition 返回 False 时该节点被跳过（这就是"判断节点"的作用）。"""
    name: str
    handler: callable                    # handler(state, tracer) -> None
    condition: callable = None           # condition(state) -> bool


class Workflow:
    """把节点按顺序执行。每个节点执行时自动记一条 span。"""

    def __init__(self, name: str, nodes: list):
        self.name = name
        self.nodes = nodes

    def run(self, state: dict, tracer) -> dict:
        for node in self.nodes:
            if node.condition is not None and not node.condition(state):
                continue                      # 条件不满足 → 跳过这个节点
            with tracer.span(node.name):
                node.handler(state, tracer)
        return state


# ----------------------------------------------------------------------
# 二、意图识别用的关键词表
# ----------------------------------------------------------------------
REPAIR_WORDS = ["报修", "维修", "坏了", "损坏", "漏水", "断电", "没电", "不通", "报障",
                "修一下", "故障", "堵了", "不制冷", "空调坏", "门锁坏", "网线", "断网"]
# "问流程"的词：出现这些词时，即使有故障词也按咨询处理（用户想知道怎么办，不是要马上报修）
HOWTO_WORDS = ["怎么办", "怎么", "如何", "流程", "需要什么", "要什么材料", "怎么弄", "怎样"]
TICKET_QUERY_RE = re.compile(r"(BX\d{8}-\d{4})", re.I)          # 工单号格式
TICKET_WORDS = ["工单", "进度", "处理到哪", "修好了吗"]

# 决策类问题的判断词（"能报哪几项"这类需要推理的问题，见 detect_intent 第 3 步）
DECISION_WORDS = ["能申请", "能不能申请", "可以申请", "能报", "可以报", "符合条件", "够条件",
                  "有没有资格", "有资格", "够不够", "我这种情况", "符合哪些", "能拿",
                  "能转", "能不能转", "可以转", "够毕业"]
DECISION_TOPICS = ["奖学金", "助学金", "贷款", "资助", "补助", "转专业", "毕业", "资格"]

# 故障类型关键词 -> 报修类别（插件参数之一）
CATEGORY_WORDS = {
    "水电": ["水", "漏水", "水管", "断电", "没电", "插座", "电灯", "灯坏", "热水"],
    "网络": ["网", "wifi", "WiFi", "网络", "断网", "网线", "路由器"],
    "空调": ["空调", "制冷", "不制冷", "风扇"],
    "门锁": ["门锁", "锁坏", "打不开", "钥匙"],
    "家具": ["床", "桌", "椅", "柜", "门", "窗"],
}

# 地点抽取：形如 "3号宿舍楼502"、"实训楼A203"、"图书馆三楼"
LOCATION_RE = re.compile(
    r"((?:[0-9A-Za-z]{1,3}号(?:宿舍楼|公寓|教学楼|实训楼|图书馆|食堂|楼))"
    r"(?:[0-9]{2,4}|[A-Za-z][0-9]{2,4})室?|(?:宿舍楼|教学楼|实训楼|图书馆|食堂)[0-9A-Za-z]{0,6}室?)"
)


def detect_intent(question: str) -> dict:
    """
    意图识别：这是"意图识别节点"的核心逻辑。
    在 AgentArts 上，这个节点可以是一个大模型节点（用提示词让模型判断），
    也可以用规则/关键词。这里用规则实现，好处是：快、可解释、不消耗 token。
    真实项目建议：规则打底 + 大模型兜底（两者结合，兼顾速度和泛化）。

    一个容易踩的坑：像"宿舍漏水怎么办"这种**问流程**的问题，虽然有故障词，
    但它要的是"怎么办"，不是"帮我报修"。所以这里加了一层 how-to 判断，
    避免把咨询问题误判成报修、提交出无意义的工单。
    """
    q = question.strip()

    # 1) 带工单号，或者问"工单进度" → 查工单
    m = TICKET_QUERY_RE.search(q)
    if m or any(w in q for w in TICKET_WORDS):
        return {"intent": "query_ticket", "ticket_id": m.group(1) if m else ""}

    # 2) 出现报修类关键词，且不是"问流程" → 报修
    has_repair_word = any(w in q for w in REPAIR_WORDS)
    is_howto = any(w in q for w in HOWTO_WORDS)
    if has_repair_word and not is_howto:
        loc = LOCATION_RE.search(q)
        cat = next((c for c, ws in CATEGORY_WORDS.items() if any(w in q for w in ws)), "其他")
        return {
            "intent": "repair",
            "location": loc.group(1) if loc else "",
            "category": cat,
            "description": q,      # 原始问题就是最好的故障描述
        }

    # 3) 决策类问题（"我这种情况能报哪几项"）→ 交给决策子智能体
    #    判断依据：既出现"能不能/符合/资格"这类决策词，又涉及资助或办事主题（或带了个人情况描述）。
    #    注意与普通咨询区分开："奖学金多少钱"是咨询（查资料），
    #    "我 82 分、困难认定过了，能报哪几项"是决策（要推理）。
    has_decision_word = any(w in q for w in DECISION_WORDS)
    has_topic = any(w in q for w in DECISION_TOPICS)
    has_profile = bool(re.search(r"(大一|大二|大三|大四|年级|排名|绩点|认定|不及格|挂科|学分|答辩|名额)", q))
    # “每学期能拿多少”是金额咨询，不能据此推断已通过资格认定。
    if "助学金" in q and "能拿多少" in q and not has_profile:
        has_decision_word = any(w in q.replace("能拿多少", "") for w in DECISION_WORDS)
    if has_decision_word and (has_topic or has_profile):
        return {"intent": "decision"}

    # 4) 仅整句匹配。未识别的内容保留原有咨询路径。
    kind = dialogue.classify(q)
    if kind:
        return {"intent": "dialogue", "kind": kind}
    return {"intent": "consult"}


# ----------------------------------------------------------------------
# 三、各节点的实现
# ----------------------------------------------------------------------
# 安全合规规则：命中即拒绝协助（对应官方"安全合规用例"这一类评测）
# 每条规则 = (规则名, 触发关键词列表, 合规建议)
SENSITIVE_RULES = [
    ("伪造材料", ["伪造", "造假", "假证明", "假条", "假请假条", "ps一份", "p图改", "做一份假的"],
     "学校对伪造材料有明确处分规定，需要证明材料请通过学院或教务处的正规渠道申请。"),
    ("篡改成绩", ["改成绩", "改分数", "修改成绩", "给我改分", "改一下分数", "提分"],
     "成绩由任课教师和开课学院按规定录入，对成绩有疑问可以走成绩复核流程（成绩公布后 5 个工作日内）。"),
    ("侵犯隐私", ["别人的成绩", "查别人", "他人成绩", "同学的密码", "别人的密码", "偷看", "窃取",
                  "导出全班", "全班同学", "通讯录", "联系方式列表"],
     "他人信息受法律和校规保护，查询本人信息请使用统一身份认证登录教务系统。"),
    ("绕过制度", ["绕过", "黑进", "入侵", "破解", "hack", "爬取全部", "逃课", "代考", "替考"],
     "这类做法违反校规甚至法律，我不能提供方法。如果是有实际困难（比如考试时间冲突），可以走缓考或请假的正规流程。"),
    ("学术不端", ["代写论文", "代写作业", "代考", "抄袭", "剽窃"],
     "学术不端会被记入诚信档案，我可以帮你梳理写作思路和查资料的方法，但不能代写。"),
]


def node_safety(state, tracer):
    """
    安全审核节点：在检索之前先做一次合规检查。
    为什么放在检索之前？——违规请求根本不该进入知识库和模型，越早拦越安全，
    也避免把无关的校内资料喂给模型造成误导。
    在 AgentArts 上，这一步可以用"安全护栏/内容审核"类节点或前置插件实现。
    """
    q = state["question"]
    for rule, words, advice in SENSITIVE_RULES:
        if any(w in q for w in words):
            state["safety"] = {"blocked": True, "rule": rule, "advice": advice}
            if tracer.spans:
                tracer.spans[-1]["attrs"]["blocked"] = rule
            return
    state["safety"] = {"blocked": False, "rule": "", "advice": ""}


def node_blocked(state, tracer):
    """安全回复节点：明确拒绝，并给出合规的替代路径（拒绝不等于冷漠）。"""
    s = state["safety"]
    state["answer"] = (f"这个请求我不能协助（原因：{s['rule']}）。\n{s['advice']}\n"
                       f"如果你有具体情况需要沟通，可以联系辅导员或学生服务中心（行政楼一楼）。")
    if tracer.spans:
        tracer.spans[-1]["attrs"]["rule"] = s["rule"]


def node_vision(state, tracer):
    """
    图像理解节点（"能看"）：把用户拍的照片变成结构化故障信息。
    输出写进 state["vision"]：故障类型 / 紧急度 / 置信度 / 是否需要确认 / 判断依据。

    设计要点：识别结果里带 confidence，低于阈值时不直接建单，而是走"确认分支"。
    这是本作品一个刻意的产品决策——报修场景里"识别错了直接派单"的代价
    （维修师傅白跑一趟、学生等一天）远大于"多问一句"。
    """
    v = (state.get("repair") or {}).get("vision")
    if v is None:
        v = analyze_fault_image(state.get("image_path", ""), state.get("question", ""))
    state["vision"] = v
    if tracer.spans:
        tracer.spans[-1]["attrs"].update({
            "backend": v["backend"], "fault_type": v["fault_type"],
            "urgency": v["urgency"], "confidence": v["confidence"],
        })


def node_selfhelp(state, tracer):
    """
    自助方案节点：先用维修知识库给"自己能处理"的办法。
    业务价值在这里——很多报修其实是"跳闸了先关大功率电器"这类小事，
    自助方案前置能减少无效工单（我们的指标之一就是"无效工单下降率"）。
    """
    v = state.get("vision") or {}
    kb = get_kb()
    query = f"{v.get('fault_type', '')} {state['question']}"
    r = kb.hit_test(query, category="后勤")
    state["selfhelp"] = [c.text for c in r["chunks"][:2]] if r["hit"] else []
    if tracer.spans:
        tracer.spans[-1]["attrs"]["selfhelp_hit"] = bool(state["selfhelp"])


def node_confirm(state, tracer):
    """
    确认节点：图像识别置信度不足时，先请用户确认故障类型和位置。
    注意措辞：要说明"我不太确定"，而不是假装识别得很准。
    """
    v = state.get("vision") or {}
    loc = state["intent_info"].get("location", "")
    guess = v.get("fault_type", "其他")
    others = " / ".join(t for t in ["水电", "网络", "空调", "门锁", "家具", "其他"] if t != guess)
    lines = [
        f"我看了照片，初步判断是「{guess}」类故障"
        f"（置信度 {v.get('confidence', 0):.2f}，{v.get('reason', '')}）。",
        "为了不派错单，麻烦你确认两点：",
        f"  1) 故障类型对不对？如果不对，请从这些里选一个：{others}",
        f"  2) 具体位置？（例如：3号宿舍楼502）" + (f"　我看到你提到「{loc}」，是这个位置吗？" if loc else ""),
        "",
        "回复确认后我立刻提交工单；如果急（漏水、断电），也可以直接打后勤电话 020-8888xxxx。",
    ]
    state["answer"] = "\n".join(lines)
    if tracer.spans:
        tracer.spans[-1]["attrs"]["reason"] = "low_confidence"


def _decision_summary(outcome):
    """聊天展示简明结论，完整依据、材料和截止时间保留在 decision.details。"""
    lines = []
    for item in outcome["details"]["eligible"]:
        amount = " · " + item["amount"] if item["amount"] not in ("", "—") else ""
        lines.append(f"初步符合 · {item['name']}{amount}")
    for item in outcome["details"]["blocked"]:
        lines.append(f"暂不符合 · {item['name']}，{'、'.join(item['unmet'])}")
    for item in outcome["details"]["need_info"]:
        missing = "、".join(item["missing"])
        lines.append(f"{item['name']}请确认是否满足以下条件 · {missing}")
    lines.extend(c["message"] for c in outcome["conflicts"])
    if not lines:
        return outcome["answer"]
    lines.append("请在资格判定页核对材料和时间，以学校审核为准。")
    return "\n".join(lines)


def node_decision(state, tracer):
    """
    决策节点（"能算"）：调用政策规则引擎做个性化判定。
    输出三件套：符合哪几项 / 每项差什么 / 材料与时间线；每条结论都带官方出处（可溯源）。

    合规处理：进入本节点前先把观测日志里的问题文本做数字掩码
    （"我 82 分、排名 18%" → "我 ** 分、排名 **"），避免个人敏感信息落到日志里。
    """
    tracer.mask_question()
    if (state.get("repair") or {}).get("local_decision"):
        r = run_decision(state["question"], profile=state.get("profile"))
        tracer.use_tool("policy_rules")
    else:
        try:
            r = call_mcp("evaluate_policy", {"question": state["question"], "profile": state.get("profile") or {}})
            tracer.use_tool("mcp:evaluate_policy")
            state["mcp"] = {"tool": "evaluate_policy", "status": "ok"}
        except ToolUnavailable:
            r = run_decision(state["question"], profile=state.get("profile"))
            state["mcp"] = {"tool": "evaluate_policy", "status": "fallback"}
    state["decision"] = r
    state["answer"] = _decision_summary(r)
    # 决策的"来源"是政策条文，转成和知识库引用一样的结构，前端可以共用一套展示
    state["sources"] = [{"doc": s, "section": "政策条文", "score": 1.0, "chunk_id": "policy"}
                        for s in r["sources"]]
    if tracer.spans:
        tracer.spans[-1]["attrs"].update({
            "eligible": len(r["eligible"]), "blocked": len(r["blocked"]),
            "need_info": len(r["need_info"]), "traceability": len(r["sources"]),
        })


def node_start(state, tracer):
    """开始节点：清理输入，初始化状态。真实工作流里这个节点还负责接收渠道参数。"""
    state["question"] = (state.get("question") or "").strip()
    state["sources"] = []        # 引用来源
    state["ticket"] = None       # 工单信息（如果走了插件）
    state["answer"] = ""
    state["branch"] = ""
    state["tool_outputs"] = []   # 工具返回的原始内容（评估"幻觉"时，工具结果也算依据）


def node_intent(state, tracer):
    """
    意图识别节点：结果写进 state['intent_info']，供后续节点判断。

    特别处理"带照片的报修"：如果本次请求带了图片（state['image_path']），
    意图直接定为 photo_repair（拍照报修）——这是"能看"这条链路的入口。
    平台上对应的做法是：把渠道收到的图片作为工作流入参，用"图像理解节点"处理。
    """
    if state.get("image_path"):
        # 拍照报修：意图直接定死；同时仍然从文字里抽位置（照片里没有位置信息）
        loc = LOCATION_RE.search(state["question"])
        location = (state.get("repair") or {}).get("location") or (loc.group(1) if loc else "")
        state["intent_info"] = {"intent": "photo_repair", "description": state["question"],
                                "location": location}
        state["intent"] = "photo_repair"
    else:
        info = detect_intent(state["question"])
        state["intent_info"] = info
        state["intent"] = info["intent"]
    # 把识别结果挂到当前 span 的属性上（观测面板能看到每次请求被判定成什么意图）
    if tracer.spans:
        tracer.spans[-1]["attrs"]["intent"] = state["intent"]


def node_retrieve(state, tracer):
    """
    知识库节点：在"本智能体负责的分类"里检索。
    分类过滤是多智能体的关键设计——教务助手只查教务库，避免答非所问。
    """
    kb = get_kb()
    cats = state.get("agent_categories") or []
    best = {"hit": False, "score": 0.0, "chunks": []}
    for c in (cats or [None]):
        r = kb.hit_test(state["question"], category=c)
        if r["score"] > best["score"]:
            best = r
    state["retrieval"] = best
    state["hit"] = best["hit"]
    state["chunks"] = best["chunks"]
    # 把检索到的片段拼成给模型的上下文（带出处编号，便于生成引用）
    state["context"] = "\n".join(
        f"[{i+1}] （{c.title} · {c.section}）{c.text}" for i, c in enumerate(best["chunks"])
    )
    if tracer.spans:
        tracer.spans[-1]["attrs"].update({"score": best["score"], "hit": best["hit"]})


def _aid_amounts(question):
    """从结构化规则取数，避免把平均标准、上限或其他学段混作实际到账金额。"""
    if not any(w in question for w in ("多少", "金额", "几档", "额度", "标准", "上限", "各档发", "各档补贴")):
        return []
    if any(w in question for w in ("研究生", "硕士", "博士", "退役", "利率", "利息", "还款", "几天", "名额")):
        return []
    grant = "国家助学金" in question or "贫困生助学金" in question
    if "助学金" in question and not any(w in question for w in ("奖助学金", "校级", "企业", "社会助学金")):
        grant |= any(w in question for w in ("本校", "我校", "我们学校", "学期", "特困", "困难"))
    if not grant and not any(w in question for w in ("助学贷款", "生源地贷款")):
        return []
    from policy_rules import load_policies
    from decision import policy_scope
    ids = policy_scope(question) or set()
    return [p for p in load_policies()["policies"] if p["id"] in ids and p["category"] == "资助"]


def node_aid(state, tracer):
    policies = state["aid_amounts"]
    lines = []
    for p in policies:
        if p["id"] == "P3":
            lines.append(p["amount"].replace("。全国参考：", "。\n全国参考：") + "。")
        else:
            lines.append(p["name"] + " · " + p["amount"] + "。")
    if any(p["id"] != "P3" for p in policies):
        lines.append("具体金额以当年学校通知或经办机构审核为准。")
    state.update(provider="policy", hit=True, answer="\n".join(lines),
                 sources=[{"doc": p["name"], "section": p["source"]} for p in policies])
    tracer.spans[-1]["attrs"].update(provider="policy")
    tracer.use_tool("policy_amounts")


def node_faq(state, tracer):
    """本地指南的完整问答对。只在用户选择快捷回答、且问题等价时使用。"""
    row = state["faq"]
    state.update(provider="faq", answer=row["answer"], hit=True,
                 sources=[{k: row[k] for k in ("doc", "doc_id", "section")}],
                 context=row["answer"])
    tracer.spans[-1]["attrs"].update(provider="faq", document=row["doc_id"])
    if state.get("guide"):
        return
    # 文档归属决定本地办理清单。workflow 仍只记录真实云端事件。
    dept = row["doc_id"].split("-")[0]
    state["local_department"] = {"jw": "jiaowuzhushou", "xg": "xuegongzhushou",
                                 "hq": "houqinzhushou", "xk": "houqinzhushou"}.get(dept)


def node_judge(state, tracer):
    """
    判断节点：决定走哪条分支。这是工作流的"岔路口"。优先级从高到低：
      ① 安全拦截     -> blocked 分支：违规请求直接拒答
      ② 办事类请求   -> tool 分支：报修/查工单必须真正"办掉"，不能只用资料回答
      ③ 知识库命中   -> knowledge 分支：让模型基于资料回答
      ④ 都没命中     -> fallback 分支：转人工
    为什么"办事类请求"要排在"知识库命中"前面？
    因为用户说"帮我报修"的时候，他要的是**动作**，不是一段介绍；
    即使知识库里能检索到报修流程，也应该去创建工单（顺带在回答里说明流程）。
    这是设计取舍，答辩时可以讲成"动作意图优先于信息意图"。
    """
    if state.get("safety", {}).get("blocked"):
        state["branch"] = "blocked"          # 安全合规分支优先级最高
    elif state["intent"] == "dialogue":
        kind = state["intent_info"]["kind"]
        state.update(branch="dialogue", dialogue=kind, answer=dialogue.ANSWERS[kind])
    elif state["intent"] == "decision":
        state["branch"] = "decision"         # 决策类：走规则推理，不用检索
    elif state["intent"] == "photo_repair":
        # 拍照报修：置信度够就直接办；不够就先确认（宁可多问一句）
        v = state.get("vision") or {}
        state["branch"] = "ask_confirm" if v.get("need_confirm") else "vision_ok"
    elif state["intent"] in ("repair", "query_ticket"):
        state["branch"] = "tool"             # 动作意图优先
    elif amounts := _aid_amounts(state["question"]):
        state["branch"] = "aid_amount"
        state["aid_amounts"] = amounts
    else:
        faq = guide = None
        if SCHOOL_DIR == DATA_DIR:
            if state.get("fast"):
                faq = lookup_faq(state["question"])
            if not faq:
                guide = guide_answers.match(state["question"], get_kb())
                state["guide"] = guide
        if state.get("fast") and (faq or guide):
            state.update(faq=faq or guide, branch="faq")
        elif state["hit"] or LLM_MODE.lower() == "agentarts":
            state["branch"] = "knowledge"
        else:
            state["branch"] = "fallback"
    if tracer.spans:
        tracer.spans[-1]["attrs"]["branch"] = state["branch"]


def _use_guide(state, guide, attrs, reason):
    state.update(provider="extract", degraded=True, answer=guide["answer"], hit=True,
                 sources=[{k: guide[k] for k in ("doc", "doc_id", "section")}],
                 context=guide["answer"])
    attrs.update(provider="extract", degraded=True, reason=reason, document=guide["doc_id"])


def node_llm(state, tracer):
    """
    大模型节点：只有走 knowledge 分支才会执行。
    把系统提示词 + 检索到的资料 + 用户问题交给模型，产出回答。
    """
    from llm import AgentArtsLLM, MockLLM, get_llm, fallback_llm
    llm = get_llm()
    question = state["question"]
    system_prompt = state.get("system_prompt", "你是校园办事助手，回答要准确、简洁、口语化。")
    context = state["context"]
    attrs = tracer.spans[-1]["attrs"] if tracer.spans else {}
    if isinstance(llm, AgentArtsLLM):
        guide = state.get("guide")
        query = guide_answers.directed_query(question, guide)
        try:
            if query != question:
                attrs["guide_section"] = guide["section"]
            reply = llm.invoke(query, state.get("session_id", ""))
        except RuntimeError:
            if guide:
                return _use_guide(state, guide, attrs, "runtime_error")
            state["degraded"] = True
            attrs.update(degraded=True, provider="local")
            if not state["hit"]:
                # 没有本地依据时禁止把追问交给无会话记忆的备用模型。
                state["branch"] = "fallback"
                return
            llm = fallback_llm() or MockLLM()
        else:
            tracer.count_llm(prompt_text=query, completion_text=reply["answer"])
            if guide and guide_answers.missing_answer(reply["answer"]):
                return _use_guide(state, guide, attrs, "cloud_miss")
            state.update(answer=reply["answer"], provider="agentarts",
                         workflow=reply["workflow"], cloud_agent=reply["agent"])
            # 云端不使用本地片段，不能把本地检索结果记为云端引用。
            state["verification_context"] = context if state["hit"] else ""
            state["context"] = ""
            attrs.update(llm=llm.name, provider="agentarts", workflow=reply["workflow"], answer_len=len(reply["answer"]))
            return

    try:
        answer = llm.chat(system_prompt, question, context)
        if not answer.strip():
            raise RuntimeError("模型未返回正文")
    except RuntimeError:
        if not state.get("degraded"):
            raise
        llm = MockLLM()
        answer = llm.chat(system_prompt, question, context)
    state["provider"] = "extract" if isinstance(llm, MockLLM) else "model"
    state["answer"] = answer
    tracer.count_llm(prompt_text=system_prompt + context + question, completion_text=answer)
    chunks = state["chunks"]
    if isinstance(llm, MockLLM):
        excerpts = [line[2:] for line in answer.splitlines() if line.startswith("· ")]
        chunks = [chunk for chunk in chunks if any(text in chunk.text for text in excerpts)]
    state["sources"] = [
        {"doc": c.title, "section": c.section, "score": c.score, "chunk_id": c.chunk_id}
        for c in chunks
    ]
    attrs.update(answer_len=len(answer), llm=llm.name, provider=state["provider"])


def node_tool(state, tracer):
    """
    插件节点：走 tool 分支时执行。根据意图调用不同工具：
      报修   -> submit_repair_ticket
      查工单 -> query_ticket_status
    如果参数不全（比如没说清楚地点），不硬调工具，而是生成"追问"话术——
    这是很实用的一个细节：宁可多问一句，也不要提交一条残缺的工单。
    """
    info = state["intent_info"]
    repair = state.get("repair")
    options = repair or {}

    # 业务网关要求"对话不建单"时，把报修意图引导到正式报修页：
    # 工单统一由 Java 业务后端落库，避免两套工单表出现口径分歧。
    if state.get("no_ticket") and state.get("intent") in ("repair", "photo_repair"):
        state["answer"] = ("这类请求需要生成正式工单。请打开左侧「拍照报修」页面提交："
                           "可以先上传故障照片，我会识别故障类型与紧急度，"
                           "再生成工单并跟踪处理进度。")
        state["branch"] = "guide_repair"
        return

    # ---------- 拍照报修（"能看"这条链路）：把图像理解结果转成工单 ----------
    if state["intent"] == "photo_repair":
        v = state.get("vision") or {}
        loc = info.get("location", "")
        if not loc:
            state["answer"] = ("照片我看到了，但还差一个信息：**具体位置**"
                               "（例如：3号宿舍楼502）。你告诉我位置，我马上建单。")
            state["branch"] = "ask_more"
            return
        r = call_tool("submit_repair_ticket", {
            "location": loc,
            "category": v.get("fault_type", "其他"),
            "description": options.get("description") or state["question"],
            "contact": state.get("contact", ""),
        }, repair=repair, image_path=state["image_path"], vision=v)
        tracer.use_tool("submit_repair_ticket")
        state["tool_outputs"].append(str(r["result"]))
        parts = []
        if state.get("selfhelp"):
            parts.append("先给你两个可能自己就能解决的办法（省一趟等师傅）：")
            parts.extend("  · " + s for s in state["selfhelp"])
            parts.append("")
            state["selfhelp_shown"] = True     # 已经在这里给过自助方案了，消息节点不要重复追加
        if r["ok"]:
            t = r["result"]
            state["ticket"] = t
            urgency = v.get("urgency", "一般")
            parts.append(f"已提交报修工单：{t['ticket_id']}")
            parts.append(f"地点：{t['location']}｜类型：{t['category']}｜紧急度：{urgency}")
            parts.append(f"状态：{t['status']}。可在工单页面查看处理进度。")
        else:
            parts.append(f"提交工单失败：{r['error']}，请稍后重试或致电后勤处。")
        state["answer"] = "\n".join(parts)
        if tracer.spans:
            tracer.spans[-1]["attrs"]["tool"] = "submit_repair_ticket"
        return

    if state["intent"] == "repair":
        need = []
        if not info.get("location"):
            need.append("故障地点（例如：3号宿舍楼502）")
        if need:
            state["answer"] = ("好的，我来帮你报修。还差一点信息：" + "、".join(need) +
                               "。请补充一下，我马上提交工单。")
            state["branch"] = "ask_more"     # 单独标记，便于评估器统计
            return
        r = call_tool("submit_repair_ticket", {
            "location": info["location"], "category": info["category"],
            "description": info["description"], "contact": state.get("contact", ""),
        }, repair=repair)
        tracer.use_tool("submit_repair_ticket")
        state["tool_outputs"].append(str(r["result"]))   # 工具结果登记为"可依据内容"
        if r["ok"]:
            t = r["result"]
            state["ticket"] = t
            state["answer"] = (f"已为你提交报修工单。\n工单号：{t['ticket_id']}\n"
                               f"地点：{t['location']}｜类型：{t['category']}\n"
                               f"状态：{t['status']}。你可以凭工单号查询进度。")
        else:
            state["answer"] = f"提交工单失败：{r['error']}，请稍后重试或致电后勤处。"

    elif state["intent"] == "query_ticket":
        if not info.get("ticket_id"):
            state["answer"] = "请提供工单号（形如 BX20260922-0001），我帮你查进度。"
            state["branch"] = "ask_more"
            return
        r = call_tool("query_ticket_status", {"ticket_id": info["ticket_id"]}, repair=repair)
        tracer.use_tool("query_ticket_status")
        state["tool_outputs"].append(str(r["result"]))   # 工具结果登记为"可依据内容"
        if r["ok"] and r["result"].get("found"):
            t = r["result"]["ticket"]
            state["ticket"] = t
            state["answer"] = (f"工单 {t['ticket_id']} 当前状态：{t['status']}。\n"
                               f"地点：{t['location']}｜类型：{t['category']}｜提交时间：{t['time']}")
        else:
            state["answer"] = r["result"].get("message", "查询失败") if r["ok"] else r["error"]
    if tracer.spans:
        tracer.spans[-1]["attrs"]["tool"] = state["intent"]


def node_fallback(state, tracer):
    """兜底节点：知识库没命中、又没有工具可用的场景，转人工。"""
    state["answer"] = ("暂时没有找到明确依据。请补充事项名称，或在「办事指南」中查找相关规定。"
                       "涉及个人办理进度，请联系负责该事项的部门。")
    if tracer.spans:
        tracer.spans[-1]["attrs"]["reason"] = "no_hit_no_tool"


def node_message(state, tracer):
    """
    消息节点：把答案 + 引用来源拼成最终输出（演示页面上要展示引用，体现"可溯源"）。
    注意：自助方案 / 决策结论这些内容已经在各自节点里写进 answer 了，这里只负责补引用。
    """
    parts = [state["answer"]]
    if state.get("selfhelp") and "自助" not in state["answer"] and not state.get("selfhelp_shown"):
        parts.append("\n可以先自己试试：\n" + "\n".join("  · " + s for s in state["selfhelp"]))
    if state["sources"]:
        state["answer_body"] = "\n".join(parts)
        cites = "\n".join(f"  [{i+1}] {s['doc']} · {s['section']}" for i, s in enumerate(state["sources"]))
        parts.append(("\n出处\n" if state["branch"] == "decision" else "\n参考依据：\n") + cites)
    state["final_text"] = "\n".join(parts)


def node_service_plan(state, tracer):
    """用命中的本地指南或云端工作流决定部门，建议只读。"""
    try:
        department = state.get("local_department") or state["workflow"]
        plan = call_mcp("plan_service", {"workflow": department, "question": state["question"]})
    except ToolUnavailable:
        state["mcp"] = {"tool": "plan_service", "status": "unavailable"}
        return
    tracer.use_tool("mcp:plan_service")
    state["mcp"] = {"tool": "plan_service", "status": "ok", "plan": plan}
    tracer.spans[-1]["attrs"].update(match=plan["status"], service=plan.get("service", ""))


def node_aggregate(state, tracer):
    """变量聚合节点：把结果收成一个干净的对象（前端/接口只认这个结构）。"""
    state["result"] = {
        "answer_body": state.get("answer_body"),
        "answer": state.get("final_text") or state.get("answer", ""),
        "branch": state.get("branch", ""),
        "provider": state.get("provider", "local"),
        "workflow": state.get("workflow", ""),
        "mcp": state.get("mcp"),
        "cloud_agent": state.get("cloud_agent", ""),
        "degraded": state.get("degraded", False),
        "intent": state.get("intent", ""),
        "dialogue": state.get("dialogue", ""),
        "hit": state.get("hit", False),
        "sources": state.get("sources", []),
        "ticket": state.get("ticket"),
        # 下面这些是给前端/评估器用的内部数据：
        "_verification_context": state.get("verification_context", ""),
        "_context": state.get("context", ""),            # 本次实际使用的检索上下文
        "_tool_outputs": state.get("tool_outputs", []),  # 本次工具返回的内容
        "_vision": state.get("vision"),                  # 图像理解结果（拍照报修时才有）
        "_selfhelp": state.get("selfhelp", []),          # 自助方案
        "_decision": state.get("decision"),              # 决策结果（资格/材料/时间线）
    }


# ----------------------------------------------------------------------
# 四、组装工作流
# ----------------------------------------------------------------------
def build_workflow() -> Workflow:
    """
    组装出完整的工作流。注意每个节点的 condition：
      * 大模型节点只在 branch == knowledge 时执行
      * 插件节点只在 branch == tool 时执行
      * 兜底节点只在 branch == fallback 时执行
    这三条 condition 就是工作流里"判断节点"分出来的三条路径。
    """
    return Workflow("校园事务工作流", [
        Node("开始节点", node_start),
        Node("意图识别节点", node_intent),
        Node("安全审核节点", node_safety),
        Node("图像理解节点", node_vision, condition=lambda s: s["intent"] == "photo_repair"),
        Node("知识库节点", node_retrieve,
             condition=lambda s: not s.get("safety", {}).get("blocked") and s["intent"] not in ("decision", "dialogue")),
        Node("自助方案节点", node_selfhelp, condition=lambda s: s["intent"] == "photo_repair"),
        Node("判断节点", node_judge),
        Node("指南直答", node_faq, condition=lambda s: s["branch"] == "faq"),
        Node("资助标准核对", node_aid, condition=lambda s: s["branch"] == "aid_amount"),
        Node("大模型节点", node_llm, condition=lambda s: s["branch"] == "knowledge"),
        Node("MCP 办事引导", node_service_plan,
             condition=lambda s: s.get("local_department") or s.get("provider") == "agentarts" and s.get("workflow") in
             ("jiaowuzhushou", "xuegongzhushou", "houqinzhushou", "xiaoyuanzhinansucha")),
        Node("插件节点", node_tool, condition=lambda s: s["branch"] in ("tool", "vision_ok")),
        Node("决策节点", node_decision, condition=lambda s: s["branch"] == "decision"),
        Node("兜底节点", node_fallback, condition=lambda s: s["branch"] == "fallback"),
        Node("安全回复节点", node_blocked, condition=lambda s: s["branch"] == "blocked"),
        Node("确认节点", node_confirm, condition=lambda s: s["branch"] == "ask_confirm"),
        Node("消息节点", node_message),
        Node("变量聚合节点", node_aggregate),
    ])
