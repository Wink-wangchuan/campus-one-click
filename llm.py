# -*- coding: utf-8 -*-
"""
llm.py —— 模型接入层
================================================================
【为什么要有这一层】
赛题2 的官方最佳实践里有一条"一键为AgentArts接入模型 / 手动接入和使用OpenAI协议模型"。
这一层就是把"换模型"这件事隔离出来：上层业务代码只调用 chat()，
不关心背后是华为云 MaaS、DeepSeek 还是本地模型。

本文件提供三种实现：
  1) MockLLM        —— 本地模拟模型，不联网。作用：让整个项目在没有 API Key 时
                       也能完整跑通（开发、调试、演示流程），并且回答是"基于检索到的
                       资料拼出来的"，不是瞎编的，所以能真实反映 RAG 的效果。
  2) OpenAICompatLLM —— 真实模型，走 OpenAI 兼容协议（华为云 MaaS / DeepSeek / vLLM 都行）。

  3) AgentArtsLLM   —— 调用平台运行时，按事件解析回答和子工作流。

【在 AgentArts 上】
这一段代码相当于"模型接入"的配置：base_url + api_key + model 三个参数，
对应平台里的自定义模型接入表单。
================================================================
"""

import json
import http.client
import re
import uuid
import urllib.request
import urllib.error

from config import (LLM_MODE, OPENAI_BASE_URL, OPENAI_API_KEY, OPENAI_MODEL,
                    LLM_TEMPERATURE, LLM_MAX_TOKENS,
                    AGENTARTS_ENDPOINT, AGENTARTS_RUNTIME, AGENTARTS_API_KEY,
                    AGENTARTS_TIMEOUT)


# ----------------------------------------------------------------------
# 一、本地模拟模型（离线可用）
# ----------------------------------------------------------------------
# 问答体答句的加权分：足够高，让"已定位到答案"的句子排到字面重合度更高的闲聊句前面，
# 又不至于把完全不相关片段里偶尔出现的一条答句顶上来（那类答句仍要靠字面得分竞争）。
# 问答体答句的加权分：问答体是"问法—答案"已经对齐好的结构，当用户问法与资料里的
# 问句一致时，这条答句几乎必然是正确答案（哪怕它只有"8000 元/年"这几个字，
# 字面重合度极低）。因此权重必须高过普通句子的字面得分，否则会被
# "国家奖学金与国家励志奖学金不可同时获得"这类句句带关键词的闲聊句压过去。
QA_BONUS = 20

# 口语 → 书面说法对照：(问题里出现的词, 资料里可能写成的同义说法)
# 只收录"问了 A、资料写 B"的常见情形。目的不是做通用同义词库，
# 而是把学生最常问的那几种说法对齐到指南的固定表述上。
SYNONYM_RULES = [
    ("几点开门", "开放时间"),
    ("几点关门", "开放时间"),
    ("开门", "开放时间"),
    ("关门", "开放时间"),
    ("开放时间", "开放时间"),
    ("多久能办好", "办理时限 工作日"),
    ("多久办完", "办理时限 工作日"),
    ("多久", "办理时限 工作日"),
    ("多少钱", "费用 元"),
    ("收费", "费用 元"),
    ("要什么材料", "所需材料"),
    ("带什么", "所需材料"),
    ("在哪办", "办理地点"),
    ("哪里办", "办理地点"),
]


class MockLLM:
    """
    一个"诚实"的模拟模型：它不会凭空编造，只会从检索到的资料里挑出相关句子，
    组织成一段带出处的回答。这样做的好处是：
      * 没有 API Key 也能把"检索 → 生成"整条链路跑通；
      * 评估环节的"幻觉检测"评估器有真实意义（因为它确实可能漏掉要点）；
      * 演示时不会因为网络问题卡住。
    在 AgentArts 上换成真实模型时，这个类不会出现在你的作品里，只是本地替身。
    """

    name = "mock-grounded-llm"

    def chat(self, system_prompt: str, user_prompt: str, context: str = "") -> str:
        """
        参数说明：
          system_prompt —— 系统提示词（角色设定），模拟模型只做展示，不参与生成逻辑
          user_prompt   —— 用户问题
          context       —— 检索到的资料片段（RAG 的"增强"部分）
        返回：
          一段回答文本
        """
        # 情况一：没有检索到资料 —— 明确拒答，而不是硬编。
        # 这一步对应官方最佳实践里的"拒答检测"评估器所考察的行为。
        if not context.strip():
            return ("抱歉，这个问题我在办事指南里没有找到依据。"
                    "建议拨打学校服务中心电话 020-8888xxxx 或到行政楼一楼窗口咨询。")

        # 情况二：有资料 —— 从资料里挑出与问题最相关的**句子**（不是整段）。
        # 打分规则：命中的"双字词"记 2 分、单字记 1 分（双字词更能代表语义）；
        # 打分相同的情况下保持检索顺序（也就是知识库给出的相关性顺序）。
        # 为什么按句子挑而不是整段照搬？——回答要短、要直接，整段照搬会让用户找不到重点。
        q_bigrams = {t for t in _terms(user_prompt) if len(t) == 2}
        q_chars = {t for t in _terms(user_prompt) if len(t) == 1}
        # 口语提问与书面资料常不同词："几点开门 / 几点关门"资料里写的是"开放时间"。
        # 这里做一层同义扩展，把这些同义说法并进检索词，否则字面匹配永远打不中。
        for w, alts in SYNONYM_RULES:
            if w in user_prompt:
                q_bigrams |= {t for t in _terms(alts) if len(t) == 2}
                q_chars |= {t for t in _terms(alts) if len(t) == 1}

        scored = []
        sents, from_qa, qa_pairs = _sentences(context)
        # 用户问"几点 / 多久 / 多少钱"时，答案往往是一句不含提问用词的事实句
        # （"几点开门" ↔ "开放时间 8:00-22:00"）。这时纯字面重合度打不出来，
        # 所以额外给"含时间/金额/期限表述"的句子一点权重。
        asks_fact = any(w in user_prompt for w in
                        ("几点", "多久", "多长时间", "多少", "什么时候", "几号", "期限", "时限"))
        for idx, sent in enumerate(sents):
            terms = set(_terms(sent))
            score = 2 * len(q_bigrams & terms) + len(q_chars & terms)
            if asks_fact and re.search(r"\d{1,2}:\d{2}|\d+\s*(?:个工作日|小时|天|分钟|元)", sent):
                score += 2
            # 问答体里的答句是"已经定位到该问句的答案"。如果用户问法和资料里的问句
            # 高度重合（问的是同一件事），这条答句就是最准的回答，哪怕答案本身
            # 与问题字面上毫无重叠（"几点开门" ↔ "8:00-22:00"）。
            if from_qa[idx] and _match_question(user_prompt, qa_pairs[idx]):
                score += QA_BONUS
            scored.append((score, idx, sent))

        # 一句"开放时间 8:00-22:00"本身不含"图书馆"三个字，只靠数字拿到 2 分；
        # 而同片段里"图书馆定期举办读书节……"句句带"图书馆"，字面分更高。
        # 资料是按段落顺序写的，同一段里紧跟在高分句后面的句子，很可能就是在
        # 回答同一件事。所以给"紧邻段首高分句的后一句"补一点分，让事实句能被选中。
        if scored:
            top = max(scored, key=lambda x: x[0])
            if top[0] >= 2:
                head = top[1]
                for i, (score, idx, sent) in enumerate(scored):
                    if idx == head + 1 and not from_qa[idx]:
                        scored[i] = (score + 2, idx, sent)

        scored.sort(key=lambda x: (-x[0], x[1]))
        picked = []
        for score, idx, s in scored:
            if score <= 0:
                break
            if s not in picked:                 # 不同片段常有重复句，去掉重复
                picked.append(s)
            # 命中指南的明确问答时，保留同一问答的后续句，避免再拼接重复正文。
            if from_qa[idx] and _match_question(user_prompt, qa_pairs[idx]):
                if idx + 1 < len(sents) and qa_pairs[idx + 1] == qa_pairs[idx] and sents[idx + 1] not in picked:
                    picked.append(sents[idx + 1])
                break
            if len(picked) == 2:
                break
        if not picked:
            picked = [s for _, _, s in scored[:2]]

        # 组织成"先结论、后依据"的格式
        body = "\n".join("· " + s for s in picked)
        return (f"根据学校办事指南，答复如下：\n{body}\n\n"
                f"（以上依据来自知识库检索结果，办理前建议以官方通知为准。）")


def _terms(text: str) -> list:
    """
    极简中文分词：把文本切成"单字 + 双字组合"，用于计算句子与问题的重合度。
    为什么不用 jieba？——为了零依赖、开箱即跑。双字组合对中文检索已经够用。
    """
    t = "".join(ch for ch in text if ch.isalnum() or '\u4e00' <= ch <= '\u9fff')
    out = []
    for i in range(len(t)):
        out.append(t[i])                        # 单字
        if i + 1 < len(t):
            out.append(t[i:i + 2])              # 双字
    return out


def _clean_line(line: str) -> str:
    """
    去掉检索上下文里的标记，得到干净正文：
      输入 "[1] （图书馆服务指南 · 一、开放时间与借阅规则）【一、开放时间与借阅规则】图书馆开放时间为……"
      输出 "图书馆开放时间为……"
    这样拼出来的回答才像人话，不会带着一串内部编号。
    """
    s = line.strip()
    # 形如 "[1] （教务处办事指南（学生版） · 二、在读证明开具）" 的头部标记：
    # 文档名自己可能带括号，所以不能"吃到第一个右括号"就停。这里的做法是：
    # 只要后面还跟着【小节】标记，就把【之前的内容整体视作头部标记扔掉。
    s = re.sub(r"^\[\d+\]\s*（", "", s)
    if "【" in s and "】" in s:
        s = s[s.index("【"):]
    else:
        # 没有小节标记时（片段被长度切断导致标记残缺），退回"删到第一个右括号"
        s = re.sub(r"^[^）]*）?", "", s)
    # 检索片段里可能一次带上多个小节标记（如"【九、…】正文【八、…】正文"），
    # 全部剥掉，否则小节标题里的字（如图书馆、联系方式）会参与打分，把正文挤下去。
    s = re.sub(r"【[^】]*】?", "", s)
    return s.strip()


def _sentences(context: str) -> tuple:
    """
    把检索上下文拆成句子：先去掉内部标记，再按中文句号/分号/问号断句。
    检索片段是按长度切的，可能一句话被切成两半；这里只按标点断句，
    不完整的尾巴会被当成一个短句参与打分，不会丢信息。

    返回三元组 (句子列表, 是否答句, 每个句子对应的原始问句)：
      * 第二个值用于给答句加权；
      * 第三个值用于判断"用户问的是不是资料里同一个问题"。
    """
    out, from_qa, qa_pairs = [], [], []
    for raw in context.split("\n"):
        line = _clean_line(raw)
        # 按"问：…答：…"切段，逐段处理，保证每个答句都配上它自己的问句。
        # 资料里这类问答是关键信息源：问句本身与用户提问高度重合，若留在候选池里
        # 会把真正含答案的答句挤掉，因此问句不进入候选池，只在打分时用来判定"问法是否一致"。
        pos = 0
        for m in re.finditer(r"问[:：](.*?)答[:：]", line):
            # 问句之前的普通正文照常拆句
            out.extend(_split_plain(line[pos:m.start()], from_qa, qa_pairs))
            cur_q = m.group(1).strip()
            pos = m.end()
            # 从答句起点到下一个"问："之间的内容都属于这条答句
            nxt = line.find("问：", pos)
            nxt2 = line.find("问:", pos)
            cands = [x for x in (nxt, nxt2) if x != -1]
            end = min(cands) if cands else len(line)
            seg = line[pos:end]
            mm = re.match(r"(.*?)(?=问[:：]|$)", seg, re.S)
            seg = mm.group(1) if mm else seg
            out.extend(_split_plain(seg, from_qa, qa_pairs, is_qa=True, qa=cur_q))
            pos = end
        # 最后一段没有问句的尾巴
        out.extend(_split_plain(line[pos:], from_qa, qa_pairs))
    return out, from_qa, qa_pairs


def _split_plain(seg: str, from_qa: list, qa_pairs: list,
                 is_qa: bool = False, qa: str = "") -> list:
    """把一个片段按标点拆成句子，并把"是否答句 / 归属问句"一并登记。"""
    res = []
    for part in re.split(r"(?<=[。；;！？])", seg):
        part = part.strip()
        # 片段是按长度硬切的，可能从半句话开始（以逗号、顿号开头）。
        # 这种残句既不适合直接念给用户，也很容易因为含数字而拉低幻觉检测得分。
        if part[:1] in ("，", "、", "）", "】"):
            continue
        if len(part) >= 4:
            res.append(part)
            from_qa.append(is_qa)
            qa_pairs.append(qa)
    return res


def _match_question(user_q: str, kb_q: str) -> bool:
    """判断用户所问与资料里那条问句是否指向同一件事（用双字词重合率）。"""
    if not kb_q:
        return False
    u = {t for t in _terms(user_q) if len(t) == 2}
    k = {t for t in _terms(kb_q) if len(t) == 2}
    if not u or not k:
        return False
    return len(u & k) / min(len(u), len(k)) >= 0.5


# ----------------------------------------------------------------------
# 二、真实模型（OpenAI 兼容协议）
# ----------------------------------------------------------------------
class OpenAICompatLLM:
    """
    走 OpenAI 兼容接口的真实模型。华为云 MaaS、DeepSeek、Moonshot、本地 vLLM
    都提供 /v1/chat/completions 接口，所以这一个类可以对接很多模型。
    """

    def __init__(self, base_url: str, api_key: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.name = f"openai-compat:{model}"

    def chat(self, system_prompt: str, user_prompt: str, context: str = "") -> str:
        # 把检索到的资料拼进用户消息里（这就是 RAG 的"增强"动作）
        if context:
            user_content = ("请严格依据下面的资料回答用户问题，不要编造资料以外的内容；"
                            "如果资料中没有答案，请明确说『资料中未提及』。\n\n"
                            "【资料】\n" + context + "\n\n【用户问题】\n" + user_prompt)
        else:
            user_content = user_prompt

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            "temperature": LLM_TEMPERATURE,
            "max_tokens": LLM_MAX_TOKENS,
        }
        req = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self.api_key,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"].strip()
        except urllib.error.HTTPError as e:
            # 把错误显式抛出去，方便在观测面板里看到失败率（这也是"稳定性监控"的一部分）
            raise RuntimeError(f"模型调用失败 HTTP {e.code}: {e.read()[:200]!r}")
        except Exception as e:
            raise RuntimeError(f"模型调用失败: {e}")


# ----------------------------------------------------------------------
# 三、AgentArts 平台智能体（"部署上线"之后走这条）
# ----------------------------------------------------------------------
# 接口来自官方《调用工作流/智能体》：POST /runtimes/{运行时名}/invocations
#   Header  : Authorization: Bearer <API Key>
#             x-hw-agentarts-session-id: <会话ID，自拟>
#   Body    : 工作流/单智能体传 {"inputs": {...}}；多智能体（controller）实测也要这一层，
#             直接发 {"query": "..."} 会被网关按参数缺失拒掉（2026-12-12 实测）
#   Response: text/event-stream 事件流（event=task_start/workflow_start/message/node_end，
#             答案在 message 事件的 data.text 里），见 _parse_agentarts_sse
# 只读取已知回答字段，过程事件、运行时 ID 和错误详情不能作为回答。
_WORKFLOWS = {
    "jiaowuzhushou": "教务助手",
    "xuegongzhushou": "学工助手",
    "houqinzhushou": "后勤助手",
    "xiaoyuanzhinansucha": "校园指南速查",
    "campus-flow": "综合事务",
}


def _answer_text(value, depth=0):
    if depth > 6:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "".join(_answer_text(item, depth + 1) for item in value)
    if isinstance(value, dict):
        if value.get("error") or value.get("error_code") or value.get("code") not in (None, 0, "0", 200, "200"):
            raise RuntimeError("AgentArts 返回错误状态")
        for key in ("answer", "text", "output", "outputs", "content", "result", "response", "data", "message"):
            text = _answer_text(value.get(key), depth + 1)
            if text:
                return text
    return ""


def _stream_agentarts(response, observer):
    """完整保留协议供最终校验，只推送 message 的可见正文。"""
    lines = []
    event = ""
    for raw in response:
        line = raw.decode("utf-8", "replace")
        lines.append(line)
        if not line.strip():
            event = ""
        elif line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:") and line[5:].strip() not in ("", "[DONE]"):
            try:
                obj = json.loads(line[5:])
            except ValueError:
                continue
            if not isinstance(obj, dict) or obj.get("error_code") or obj.get("error"):
                continue
            data = obj.get("data", obj)
            if obj.get("event", event) == "message":
                text = data.get("text") if isinstance(data, dict) else data
                if isinstance(text, str) and text.strip():
                    observer(text)
    return "".join(lines)


def _parse_agentarts(raw, content_type):
    """返回本次调用的正文和可识别的子工作流，避免在单例上保存请求状态。"""
    body = raw.lstrip("\ufeff").strip()
    stream = "event-stream" in content_type.lower() or body.startswith(("data:", "event:", ":"))
    parts, workflow = [], ""
    event_name = ""
    for line in (body.splitlines() if stream else [body]):
        if stream:
            if not line.strip():
                event_name = ""
            if line.startswith("event:"):
                event_name = line[6:].strip()
            if not line.startswith("data:"):
                continue
            line = line[5:].strip()
            if not line or line == "[DONE]":
                continue
        try:
            obj = json.loads(line)
        except ValueError as exc:
            raise RuntimeError("AgentArts 返回格式异常") from exc
        kind = obj.get("event", event_name) if isinstance(obj, dict) else event_name
        data = obj.get("data", obj) if isinstance(obj, dict) else obj
        if isinstance(obj, dict) and (obj.get("error_code") or obj.get("error")):
            raise RuntimeError("AgentArts 返回错误状态")
        if kind in ("error", "task_error", "workflow_error", "task_failed", "workflow_failed") or (
            isinstance(data, dict) and data.get("status") in ("failed", "error")
        ):
            raise RuntimeError("AgentArts 工作流失败")
        if kind == "workflow_start" and isinstance(data, dict):
            name = data.get("workflow_name")
            if isinstance(name, str) and name in _WORKFLOWS:
                workflow = name
        elif kind == "message":
            text = data.get("text") if isinstance(data, dict) else data
            if isinstance(text, str):
                parts.append(text)
        elif not kind:
            parts.append(_answer_text(obj))
    answer = "".join(parts).strip()
    if not answer:
        raise RuntimeError("AgentArts 未返回回答")
    return answer, workflow


class AgentArtsLLM:
    """
    调用华为云 AgentArts 运行时里已发布的智能体。

    与 OpenAICompatLLM 的区别：
      * 这里请求的是"智能体"而不是"模型"——提示词、知识库、工具编排都在平台侧，
        所以本地传过去的只有用户问题，不再塞 system_prompt 和检索资料（避免双重 RAG）；
      * 认证用 API Key（部署时选的入站认证方式），不是 MaaS 的模型 Key。

    答辩口径：这一段代码就是"本地系统如何调用已部署上云的智能体"的证据。
    """

    def __init__(self, endpoint: str, runtime: str, api_key: str, timeout: int = 60):
        self.endpoint = endpoint.rstrip("/")
        self.runtime = runtime
        self.api_key = api_key
        self.timeout = timeout
        self.name = f"agentarts:{runtime}"

    @property
    def url(self) -> str:
        return f"{self.endpoint}/runtimes/{self.runtime}/invocations"

    def chat(self, system_prompt: str, user_prompt: str, context: str = "") -> str:
        return self.invoke(user_prompt)["answer"]

    def invoke(self, user_prompt: str, session_id: str = "") -> dict:
        # 只发用户问题：知识检索、提示词、多智能体路由全部在平台侧完成
        # （2026-12-13 已修复：控制器 workflow_switch_enabled=true + 子工作流意图字段补齐 +
        #   子工作流重新发布并重新绑定后，平台内知识检索正常返回并带出处，
        #   因此端侧不再注入本地检索片段，避免"本地检索 + 平台检索"的双重 RAG）。
        # 多智能体（type=controller）运行时要求 {"inputs": {...}} 包一层，
        # 直接发 {"query": ...} 会被网关按"参数缺失"拒掉。
        payload = {"inputs": {"query": user_prompt}}
        req = urllib.request.Request(
            self.url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self.api_key,
                "x-hw-agentarts-session-id": session_id or "campus-" + uuid.uuid4().hex,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                content_type = resp.headers.get("Content-Type", "")
                from observability import answer_observer
                observer = answer_observer.get()
                if observer and "event-stream" in content_type.lower():
                    raw = _stream_agentarts(resp, observer)
                else:
                    raw = resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            # 401/403 多半是 Key 不对或没做入站认证；404 一般是运行时名或网关域名写错
            raise RuntimeError(f"AgentArts HTTP {e.code}") from e
        except (OSError, http.client.HTTPException) as e:
            raise RuntimeError("AgentArts 连接异常") from e

        answer, workflow = _parse_agentarts(raw, content_type)
        return {"answer": answer, "workflow": workflow, "agent": _WORKFLOWS.get(workflow, "")}


# ----------------------------------------------------------------------
# 四、工厂函数：按配置返回合适的模型实例
# ----------------------------------------------------------------------
_llm_instance = None


def get_llm():
    """
    返回全局唯一的模型实例（单例）。
    选择逻辑（对应 config.LLM_MODE）：
      auto      -> 配了 OPENAI_API_KEY 就用真实模型，否则用 Mock
      mock      -> 强制 Mock
      api       -> 强制真实模型（没配 Key 会直接报错，方便及早发现问题）
      agentarts -> 调用 AgentArts 运行时里已发布的智能体（没配 Key 直接报错）
    """
    global _llm_instance
    if _llm_instance is not None:
        return _llm_instance

    mode = LLM_MODE.lower()
    if mode == "mock":
        _llm_instance = MockLLM()
    elif mode == "agentarts":
        if not AGENTARTS_API_KEY:
            raise RuntimeError(
                "LLM_MODE=agentarts 但没有 AGENTARTS_API_KEY："
                "请设置环境变量，或用 python keybox.py set AGENTARTS_API_KEY 存入保险箱"
            )
        _llm_instance = AgentArtsLLM(
            AGENTARTS_ENDPOINT, AGENTARTS_RUNTIME, AGENTARTS_API_KEY, AGENTARTS_TIMEOUT
        )
    elif mode == "api":
        if not OPENAI_API_KEY:
            raise RuntimeError("LLM_MODE=api 但没有设置 OPENAI_API_KEY 环境变量")
        _llm_instance = OpenAICompatLLM(OPENAI_BASE_URL, OPENAI_API_KEY, OPENAI_MODEL)
    else:  # auto
        if OPENAI_API_KEY:
            _llm_instance = OpenAICompatLLM(OPENAI_BASE_URL, OPENAI_API_KEY, OPENAI_MODEL)
        else:
            _llm_instance = MockLLM()
    return _llm_instance


def fallback_llm():
    """
    agentarts 模式下的兜底：平台运行时超时/鉴权失败时，回落到底座模型（MiniMax 等）。
    返回 None 时由工作流选择本地指南摘录或提示补充事项。
    """
    global _llm_instance
    if isinstance(_llm_instance, AgentArtsLLM) and OPENAI_API_KEY:
        return OpenAICompatLLM(OPENAI_BASE_URL, OPENAI_API_KEY, OPENAI_MODEL)
    return None


def llm_mode_desc() -> str:
    """给观测面板和 README 用的一句话说明，方便答辩时讲清楚当前用的是哪个模型。"""
    llm = get_llm()
    if isinstance(llm, MockLLM):
        return f"{llm.name}（本地模拟）"
    if isinstance(llm, AgentArtsLLM):
        return f"{llm.name}（华为云 AgentArts 平台智能体）"
    return f"{llm.name}（真实模型）"
