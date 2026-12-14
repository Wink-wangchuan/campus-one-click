# -*- coding: utf-8 -*-
"""
observability.py —— 观测（Trace / Metric / Token 成本）
================================================================
【这个文件干什么】
官方最佳实践里有两个主题："第三方智能体观测"和"Token成本治理"。核心思想是：
每次智能体被调用，都要留下可分析的数据——
  * Trace（调用链路）：这次请求经过了哪些节点/工具，每步花了多少毫秒；
  * Metric（运行指标）：请求数、平均时延、P95 时延、命中率、失败率；
  * 成本：本次调用消耗多少 token、折算多少钱。

在 AgentArts 上，这些数据是"上报"到平台的观测看板的（官方文档：
ops-agentarts《上报AgentArts中的智能体数据》）。本地项目里，我们把同样结构的数据
写成 JSONL 文件，并在演示页面里画成指标卡——结构和平台一致，方便迁移。

【数据结构】
每条 trace 记录长这样：
{
  "trace_id": "t-20260922-0001",
  "question": "怎么申请奖学金？",
  "agent": "学工助手",
  "branch": "knowledge",          # 走的是知识库分支还是工单分支
  "hit": true,
  "tools": ["submit_repair_ticket"],
  "total_ms": 12.4,
  "prompt_tokens": 320,
  "completion_tokens": 88,
  "cost_cny": 0.0005,
  "spans": [{"name": "意图识别", "ms": 1.2, "attrs": {...}}, ...]
}
================================================================
"""

import json
import os
import time
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from uuid import uuid4

from config import (TRACE_FILE, CHARS_PER_TOKEN, PRICE_PER_1K_PROMPT,
                    PRICE_PER_1K_COMPLETION)


# ----------------------------------------------------------------------
# 一、Token 与成本估算
# ----------------------------------------------------------------------
answer_observer = ContextVar("answer_observer", default=None)
span_observer = ContextVar("span_observer", default=None)


def estimate_tokens(text: str) -> int:
    """
    粗略估算 token 数。中文里 1 个 token 大约对应 1.5 个汉字，
    所以这里用 字符数 / 1.5 取整。
    注意：这是估算值，用于本地演示；真实计费以平台账单为准（这一点要在答辩时说清楚，
    不要说成"精确值"，评委最反感夸大数据）。
    """
    if not text:
        return 0
    return max(1, int(len(text) / CHARS_PER_TOKEN))


def estimate_cost(prompt_tokens: int, completion_tokens: int) -> float:
    """按每千 token 单价估算费用（元）。"""
    return round(prompt_tokens / 1000 * PRICE_PER_1K_PROMPT
                 + completion_tokens / 1000 * PRICE_PER_1K_COMPLETION, 6)


# ----------------------------------------------------------------------
# 二、Tracer：一次请求的链路追踪器
# ----------------------------------------------------------------------
class Tracer:
    """
    用法（配合 with 语句，自动记录耗时）：

        tracer = Tracer("怎么申请奖学金？")
        with tracer.span("意图识别", category="学工"):
            ...
        tracer.record()

    嵌套的 span 也支持（比如"大模型生成"里再细分"拼接提示词"），
    用 parent 字段标出层级，方便画调用链。
    """

    def __init__(self, question: str):
        # 保留按时间查找的前缀，避免不同进程在同一毫秒内生成相同的记录主键。
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
        self.trace_id = f"t-{stamp}-{uuid4().hex[:12]}"
        self.question = question
        self.spans = []
        self._stack = []          # 用于判断 span 的父子关系
        self.started = time.time()
        self.tools = []           # 本次请求调用过的工具名
        self.branch = ""          # 分支标记（knowledge / ticket / fallback）
        self.hit = False
        self.agent = ""           # 由哪个子智能体处理
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.error = ""           # 出错时记录错误信息（用于失败率统计）
        self.question_masked = False   # 是否对问题文本做了脱敏（决策类请求会脱敏）

    @contextmanager
    def span(self, name: str, **attrs):
        """
        记录一个步骤的耗时与属性。attrs 会原样存进 trace，便于分析。

        实现要点：span 记录**先**追加进列表再 yield，这样在 with 块内部
        （也就是节点自己的代码里）可以直接写 tracer.spans[-1]["attrs"][...] 补充属性，
        不会把属性挂到上一个节点上去；耗时在 finally 里回填。
        """
        start = time.time()
        parent = self._stack[-1] if self._stack else None
        record = {
            "name": name,
            "parent": parent,
            "ms": 0.0,
            "attrs": {k: v for k, v in attrs.items() if v is not None},
        }
        self.spans.append(record)
        self._stack.append(name)
        observer = span_observer.get()
        failed = False
        if observer:
            observer(name, None)
        try:
            yield
        except Exception:
            failed = True
            raise
        finally:
            self._stack.pop()
            record["ms"] = round((time.time() - start) * 1000, 2)
            if observer:
                observer(name, record["ms"], failed)

    def count_llm(self, prompt_text: str, completion_text: str):
        """登记一次模型调用的 token 消耗。"""
        self.prompt_tokens += estimate_tokens(prompt_text)
        self.completion_tokens += estimate_tokens(completion_text)

    def use_tool(self, tool_name: str):
        """登记一次工具调用（观测面板要统计"工具调用次数"）。"""
        self.tools.append(tool_name)

    def mask_question(self):
        """
        合规处理：把问题文本里的数字替换成 *（决策类请求专用）。
        为什么只掩码数字：决策场景里敏感的是"分数、排名、金额"这类数值；
        掩码后日志仍然能用来做分析（问题长度、意图分布、时延统计），
        但看不出"谁考了多少分"——这就是最小必要原则的落地。
        """
        import re as _re
        self.question = _re.sub(r"\d", "*", self.question)
        self.question_masked = True

    def to_dict(self) -> dict:
        total_ms = round((time.time() - self.started) * 1000, 2)
        return {
            "trace_id": self.trace_id,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "question": self.question,
            "question_masked": self.question_masked,   # 该条日志是否已脱敏（合规审计用）
            "agent": self.agent,
            "branch": self.branch,
            "hit": self.hit,
            "tools": self.tools,
            "total_ms": total_ms,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "cost_cny": estimate_cost(self.prompt_tokens, self.completion_tokens),
            "error": self.error,
            "spans": self.spans,
        }

    def record(self):
        """把本次 trace 追加写入 JSONL 文件（一行一条，方便后续用脚本分析）。"""
        os.makedirs(os.path.dirname(TRACE_FILE), exist_ok=True)
        with open(TRACE_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(self.to_dict(), ensure_ascii=False) + "\n")


# ----------------------------------------------------------------------
# 三、指标汇总：读取所有 trace，算出观测面板要展示的数字
# ----------------------------------------------------------------------
def load_traces(limit: int = None) -> list:
    """读取 trace 文件（默认全部）。"""
    if not os.path.exists(TRACE_FILE):
        return []
    rows = []
    with open(TRACE_FILE, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows[-limit:] if limit else rows


def percentile(values: list, p: float) -> float:
    """简单百分位计算（P95 时延这类指标用）。"""
    if not values:
        return 0.0
    values = sorted(values)
    idx = min(len(values) - 1, int(round((p / 100) * (len(values) - 1))))
    return round(values[idx], 2)


def summary() -> dict:
    """
    汇总指标。对应官方"观测"里要看的几类数据：
      请求量 / 时延（平均、P95）/ 命中率 / 工具调用 / Token 与成本 / 失败率
    """
    rows = load_traces()
    if not rows:
        return {"请求数": 0, "提示": "还没有调用记录，先跑一次 run_demo.py"}

    latencies = [r["total_ms"] for r in rows]
    hits = [r for r in rows if r["branch"] == "knowledge"]
    hit_ok = [r for r in hits if r["hit"]]
    tool_calls = sum(len(r["tools"]) for r in rows)
    prompt_tk = sum(r["prompt_tokens"] for r in rows)
    completion_tk = sum(r["completion_tokens"] for r in rows)
    errors = [r for r in rows if r["error"]]
    by_agent = {}
    for r in rows:
        by_agent[r["agent"]] = by_agent.get(r["agent"], 0) + 1

    return {
        "请求数": len(rows),
        "平均时延(ms)": round(sum(latencies) / len(latencies), 2),
        "P95时延(ms)": percentile(latencies, 95),
        "知识库分支命中率": f"{len(hit_ok)}/{len(hits)}" + (f" = {len(hit_ok)/len(hits)*100:.1f}%" if hits else ""),
        "工具调用次数": tool_calls,
        "Prompt Tokens": prompt_tk,
        "Completion Tokens": completion_tk,
        "估算总成本(元)": estimate_cost(prompt_tk, completion_tk),
        "失败数": len(errors),
        "各智能体处理量": by_agent,
    }


def reset():
    """清空观测数据（演示前重置用）。"""
    if os.path.exists(TRACE_FILE):
        os.remove(TRACE_FILE)
