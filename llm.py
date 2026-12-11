# -*- coding: utf-8 -*-
"""
llm.py —— 模型接入层
================================================================
【为什么要有这一层】
赛题2 的官方最佳实践里有一条"一键为AgentArts接入模型 / 手动接入和使用OpenAI协议模型"。
这一层就是把"换模型"这件事隔离出来：上层业务代码只调用 chat()，
不关心背后是华为云 MaaS、DeepSeek 还是本地模型。

本文件提供两个实现：
  1) MockLLM        —— 本地模拟模型，不联网。作用：让整个项目在没有 API Key 时
                       也能完整跑通（开发、调试、演示流程），并且回答是"基于检索到的
                       资料拼出来的"，不是瞎编的，所以能真实反映 RAG 的效果。
  2) OpenAICompatLLM —— 真实模型，走 OpenAI 兼容协议（华为云 MaaS / DeepSeek / vLLM 都行）。

【在 AgentArts 上】
这一段代码相当于"模型接入"的配置：base_url + api_key + model 三个参数，
对应平台里的自定义模型接入表单。
================================================================
"""

import json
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

        scored = []
        for idx, sent in enumerate(_sentences(context)):
            terms = set(_terms(sent))
            score = 2 * len(q_bigrams & terms) + len(q_chars & terms)
            scored.append((score, idx, sent))

        scored.sort(key=lambda x: (-x[0], x[1]))
        picked = [s for score, _, s in scored if score > 0][:2] or [s for _, _, s in scored[:2]]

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
    s = re.sub(r"^\[\d+\]\s*（[^）]*）", "", s)     # 去掉 [编号] （文档 · 小节）
    s = re.sub(r"^【[^】]*】", "", s)               # 去掉 【小节】前缀
    return s.strip()


def _sentences(context: str) -> list:
    """
    把检索上下文拆成句子：先去掉内部标记，再按中文句号/分号/问号断句。
    检索片段是按长度切的，可能一句话被切成两半；这里只按标点断句，
    不完整的尾巴会被当成一个短句参与打分，不会丢信息。
    """
    out = []
    for raw in context.split("\n"):
        for part in re.split(r"(?<=[。；;！？])", _clean_line(raw)):
            part = part.strip()
            if len(part) >= 8:          # 太短的片段（标题、符号）不参与
                out.append(part)
    return out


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
#   Body    : 单智能体/多智能体传 {"query": "..."}；工作流传 {"inputs": {...}}
#   Response: 由智能体自己决定，平台透传（常见为 {"answer": "..."}）
# 所以这里对返回做了"宽容解析"：先找常见字段，找不到再把整个 JSON 里的第一段
# 非空文本取出来——这样平台侧不管用什么字段名，本地都不至于解析失败。
_ANSWER_KEYS = ("answer", "response", "output", "content", "text", "result", "message")


def _deep_text(node, depth: int = 0) -> str:
    """从任意 JSON 结构里挖出第一段非空文本（最多下钻 4 层，防止极端嵌套）。"""
    if node is None or depth > 4:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, (int, float)):
        return str(node)
    if isinstance(node, list):
        for item in node:
            text = _deep_text(item, depth + 1)
            if text.strip():
                return text
        return ""
    if isinstance(node, dict):
        for key in _ANSWER_KEYS:            # 优先认常见字段名
            if key in node:
                text = _deep_text(node[key], depth + 1)
                if text.strip():
                    return text
        for value in node.values():          # 兜底：按顺序找第一段文本
            text = _deep_text(value, depth + 1)
            if text.strip():
                return text
    return ""


def _extract_answer(raw: str) -> str:
    """把响应体转成纯文本：JSON 走宽容解析，非 JSON 原样返回。"""
    body = raw.strip()
    if not body:
        return ""
    try:
        return _deep_text(json.loads(body))
    except Exception:
        return body


def _parse_sse_text(raw: str) -> str:
    """
    流式响应（text/event-stream）解析：逐个 data: 分片取文本再拼接。
    相邻重复分片会被去掉——部分实现会在每个分片里回传完整答案，硬拼会重复。
    """
    parts = []
    for line in raw.splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        chunk = line[len("data:"):].strip()
        if not chunk or chunk == "[DONE]":
            continue
        text = _extract_answer(chunk) if chunk[0] in "{[" else chunk
        if text and (not parts or text != parts[-1]):
            parts.append(text)
    return "".join(parts) if parts else _extract_answer(raw)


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
        # 会话 ID：同一进程内复用，平台侧可据此串起多轮对话
        self.session_id = "campus-" + uuid.uuid4().hex[:24]

    @property
    def url(self) -> str:
        return f"{self.endpoint}/runtimes/{self.runtime}/invocations"

    def chat(self, system_prompt: str, user_prompt: str, context: str = "") -> str:
        # 只发用户问题：平台侧智能体自带提示词与知识库（见 config 里的说明）
        payload = {"query": user_prompt}
        req = urllib.request.Request(
            self.url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self.api_key,
                "x-hw-agentarts-session-id": self.session_id,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                content_type = resp.headers.get("Content-Type", "")
                raw = resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            # 401/403 多半是 Key 不对或没做入站认证；404 一般是运行时名或网关域名写错
            raise RuntimeError(f"AgentArts 调用失败 HTTP {e.code}: {e.read()[:300]!r}")
        except Exception as e:
            raise RuntimeError(f"AgentArts 调用失败: {e}")

        text = _parse_sse_text(raw) if "event-stream" in content_type else _extract_answer(raw)
        if not text.strip():
            raise RuntimeError(f"AgentArts 返回内容为空: {raw[:300]!r}")
        return text.strip()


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


def llm_mode_desc() -> str:
    """给观测面板和 README 用的一句话说明，方便答辩时讲清楚当前用的是哪个模型。"""
    llm = get_llm()
    if isinstance(llm, MockLLM):
        return f"{llm.name}（本地模拟）"
    if isinstance(llm, AgentArtsLLM):
        return f"{llm.name}（华为云 AgentArts 平台智能体）"
    return f"{llm.name}（真实模型）"
