# -*- coding: utf-8 -*-
"""
config.py —— 全局配置
================================================================
【这个文件在项目里的角色】
把所有"可调参数"集中在一个地方，方便你在答辩时说明：
"我们的知识库分段长度、命中阈值、模型参数都是可配置的，改这里就能调优。"

【和 AgentArts 平台的对应关系】
  CHUNK_SIZE / CHUNK_OVERLAP  ->  AgentArts 知识库的"层级分段切分"设置
  HIT_THRESHOLD               ->  AgentArts 工作流"判断节点"的命中/未命中分界
  LLM_*                       ->  AgentArts 的"模型接入"（MaaS 预置模型或自定义模型）
  PRICE_*                     ->  用于观测面板里的 Token 成本估算（对应官方"Token成本治理"）
================================================================
"""

import os

# ---------- 项目基本信息 ----------
PROJECT_NAME = "校园办事通 · 一句话办事的校园事务智能体"
VERSION = "1.0.0"

# 项目根目录（本文件所在目录）；所有数据文件都放在它下面的 data/ 里
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
SCHOOL_DIR = os.getenv("CAMPUS_SCHOOL_DIR") or DATA_DIR
KB_DIR = os.path.join(SCHOOL_DIR, "kb")                 # 知识库语料目录（.md 文件）
TRACE_FILE = os.path.join(DATA_DIR, "traces.jsonl")   # 观测日志（每次问答一行 JSON）
TICKET_FILE = os.path.join(DATA_DIR, "tickets.jsonl") # 工单记录（插件写入）
EVAL_FILE = os.path.join(DATA_DIR, "eval_cases.json") # 评测集
EVAL_REPORT = os.path.join(DATA_DIR, "eval_report.md")# 评估报告（评估器产出）

# ---------- 知识库检索参数 ----------
# 分段长度：官方文档里叫"层级分段切分"。太大→检索不准，太小→上下文被切碎。
# 【调优记录】最初设成 180 字，结果"助学金什么时候发"这类问题检索到的片段
# 正好在"按学期发放"处被切断，回答里漏掉了关键信息（评估时被正确性评估器抓到）。
# 把分段调到 320 字后，我们这种"一节一个小标题"的语料基本能整节入块，问题消失。
# 结论：分段长度要结合语料结构来定——这就是官方强调"分段策略影响检索质量"的含义。
CHUNK_SIZE = 320
CHUNK_OVERLAP = 60

# 命中阈值：检索到的最高分低于这个值，就认为"知识库没命中"，
# 工作流会走"未命中分支"（转人工/生成工单），而不是让模型硬答。
# 这个阈值就是 AgentArts 工作流里"判断节点"的比较条件。
HIT_THRESHOLD = 1.2

# 每次检索返回的片段数（AgentArts 里叫 TopK）
TOP_K = 3

# ---------- 模型接入参数 ----------
# LLM_MODE 四种取值：
#   "auto"      -> 有 API Key 就用真实模型，没有就退回本地 Mock（离线可跑，方便开发调试）
#   "mock"      -> 强制使用本地 Mock 模型（不联网，演示流程用）
#   "api"       -> 强制使用 OpenAI 兼容接口的真实模型
#   "agentarts" -> 调用已发布到华为云 AgentArts 运行时的智能体（答辩/公网演示用）
LLM_MODE = os.environ.get("LLM_MODE", "auto")


# ---------- 凭据从哪来（环境变量 > 加密保险箱）----------
# 【为什么要加保险箱】原来 API Key 只能靠环境变量传，落地就得写进某个文件，
# 而明文写的 Key 一旦项目被打包上交、截图或者拷走就跟着泄了。
# 现在多了一条路：keybox.py 把密钥**加密**存在项目之外的 ~/.campus-agent/keys/，
# Windows 用系统 DPAPI、Linux 用 systemd-creds（都绑本机本用户），口令后端做兜底。
# 于是"存 key"和"用 key"分开了：项目里只有代码，密钥在密文文件里。
#   存：printf '%s' 'sk-xxx' | python keybox.py set OPENAI_API_KEY   （值不回显、不进命令行历史）
#   看：python keybox.py ls          （只看打码预览和后端类型）
def _secret_from_keybox(name: str) -> str:
    """环境变量没给就去加密保险箱取；取不到返回空串（业务自动走降级路径，不报错）。"""
    try:
        import keybox                     # 根目录模块，纯标准库，无循环依赖
        return keybox.get_secret(name)
    except Exception:
        return ""


def _key_source(env_name: str, value: str) -> str:
    if os.environ.get(env_name):
        return "环境变量"
    return "加密保险箱" if value else "未配置"


# OpenAI 兼容接口配置。生产环境默认接入移动云 Coding 端点的 MiniMax-M2.5，
# 也支持华为云 ModelArts MaaS（盘古）、本地 vLLM —— 改 base_url 和 model 就能换模型，
# 这一点和 AgentArts"自定义接入模型"是一致的。
OPENAI_BASE_URL = os.environ.get("OPENAI_BASE_URL", "https://zhenze-guangzhou8.cmecloud.cn/api/coding/v1")


def _text_api_key() -> str:
    """
    取文本模型密钥：环境变量优先；没配就按接入方选择保险箱里的条目。

    · MaaS（modelarts-maas.com）用 MAAS_API_KEY —— 它和某些 Coding 套餐的
      OPENAI_API_KEY 不是同一种凭据，混用会被 MaaS 以 401/81003 拒绝；
    · 其他 OpenAI 兼容服务仍用 OPENAI_API_KEY。
    """
    env_value = os.environ.get("OPENAI_API_KEY")
    if env_value:
        return env_value
    if "modelarts-maas" in OPENAI_BASE_URL:
        return _secret_from_keybox("MAAS_API_KEY") or _secret_from_keybox("OPENAI_API_KEY")
    return _secret_from_keybox("OPENAI_API_KEY") or _secret_from_keybox("MINIMAX_API_KEY")


OPENAI_API_KEY = _text_api_key()
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "MiniMax-M2.5")
LLM_TEMPERATURE = 0.2      # 办事问答场景要稳，温度调低
LLM_MAX_TOKENS = 1000      # M2.5 会先输出 reasoning，给回答留足 token

# ---------- 视觉模型（"能看"这一层）----------
# 默认走服务器本地 Ollama（OpenAI 兼容 /v1），照片不出内网。
# 换华为云 MaaS / 云厂商视觉接口只需改这几个环境变量。
# 本地 Ollama 不校验密钥，但 OpenAI 兼容层要求 Authorization 头非空，故给占位值。
VISION_BASE_URL = os.environ.get("VISION_BASE_URL", "http://127.0.0.1:11434/v1")
VISION_MODEL = os.environ.get("VISION_MODEL", "deepseek-v4-pro-qwen3.5-9b:latest")
VISION_API_KEY = (os.environ.get("VISION_API_KEY")
                  or _secret_from_keybox("VISION_API_KEY")
                  or ("ollama" if VISION_BASE_URL.startswith("http://127.0.0.1") else ""))
VISION_KEY_SOURCE = _key_source("VISION_API_KEY", VISION_API_KEY)
# 兜底视觉模型：主模型超时/报错/给出非法结构时改用它再试一次，仍失败才降级为人工确认。
# 为什么需要：deepseek-v4-pro-qwen3.5-9b 对同一张图多次识别结论不一致（实测「其他/水电/其他」），
# 报修场景"识别错了直接建单"的代价远大于多调一次模型；qwen3-vl-8b 实测 3 次结果稳定。
VISION_FALLBACK_MODEL = os.environ.get("VISION_FALLBACK_MODEL", "qwen3-vl-8b:latest")
# 置信度低于此值就要求用户确认后再建单（原为 0.6：新模型对空白图恰好给 0.6，会漏掉确认）
VISION_CONFIRM_THRESHOLD = float(os.environ.get("VISION_CONFIRM_THRESHOLD", "0.7"))
OPENAI_KEY_SOURCE = _key_source("OPENAI_API_KEY", OPENAI_API_KEY)

# ---------- 华为云 AgentArts 运行时（"部署上线"这一环）----------
# 为什么单独一段：赛题2 要求智能体最终部署在 AgentArts 上运行，而本项目又保留了
# 本地/自有云模型作为断网兜底。两者用 LLM_MODE 一个开关切换，业务代码不动。
#   平台地址：渠道管理里"API 调用"给出的网关域名（每个账号/运行时不同）
#   运行时名：以控制台调用路径为准，默认使用本项目记录的多智能体运行时
#   API Key ：使用运行时入站认证密钥，存环境变量或加密保险箱（keybox.py set AGENTARTS_API_KEY）
# 注意：知识检索、意图路由与回答生成全部在平台侧完成（2026-12-13 已调通），
#       本地只负责业务动作（报修建单、资格判定、图像识别）与端侧权限。
AGENTARTS_ENDPOINT = os.environ.get(
    "AGENTARTS_ENDPOINT",
    "https://defaultgw-miztsy3bme.cn-southwest-2.huaweicloud-agentarts.com",
).rstrip("/")
AGENTARTS_RUNTIME = os.environ.get(
    "AGENTARTS_RUNTIME", "campus-master-v3-rt"
)
AGENTARTS_API_KEY = os.environ.get("AGENTARTS_API_KEY") or _secret_from_keybox("AGENTARTS_API_KEY")
AGENTARTS_KEY_SOURCE = _key_source("AGENTARTS_API_KEY", AGENTARTS_API_KEY)
# 超时按"多智能体一跳"给：主控选子智能体 + 子工作流内部节点，2026-12-12 实测单条
# 「选课什么时候开始？」约 49s、「助学贷款怎么申请？」约 112s，60s 会被本地主动掐断。
AGENTARTS_TIMEOUT = int(os.environ.get("AGENTARTS_TIMEOUT", "180"))

# ---------- 观测与成本估算参数 ----------
# 中文大致 1 个 token ≈ 1.5 个汉字（粗略估算，用于本地观测面板；真实值以平台账单为准）
CHARS_PER_TOKEN = 1.5
# 价格按"每千 token 多少元"估算，仅用于演示"Token 成本治理"这个能力
PRICE_PER_1K_PROMPT = 0.001
PRICE_PER_1K_COMPLETION = 0.002

# ---------- 服务端口 ----------
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8010   # 本地 Demo 端口（换成别的也行）

# ---------- 数据后端（真数据库）----------
# 为什么要加这一层：原来的演示版把工单写到 tickets.jsonl、观测写到 traces.jsonl，
# 适合"一个人在本机跑通流程"，但不算真正的后端——不能并发写、不能按条件查询、
# 不能做状态流转、也没法让多个人同时访问同一份数据。
# 现在多了 SQLite 这一档：数据落在数据库里，接口从库里读，状态改在库里留痕。
#   jsonl  —— 默认档：不配任何东西就能跑（答辩现场最稳）
#   sqlite —— 真实后端档：`CAMPUS_STORAGE=sqlite python -m backend.cli serve`
STORAGE_BACKEND = os.environ.get("CAMPUS_STORAGE", "jsonl")

# 数据库文件（SQLite 一个文件就是整个库，方便随项目一起带走）
DB_FILE = os.environ.get("CAMPUS_DB", os.path.join(DATA_DIR, "campus.db"))

# 上传照片目录（正式项目里应换成对象存储 OBS，这里存本地并记录元数据）
UPLOAD_DIR = os.environ.get("CAMPUS_UPLOAD_DIR", os.path.join(DATA_DIR, "uploads"))

# 后端服务监听地址/端口（部署到服务器时用环境变量覆盖）
# 默认只监听本机；部署到服务器时指定 tailnet 内网 IP（不要用 0.0.0.0 对全网暴露）
BACKEND_HOST = os.environ.get("CAMPUS_HOST", "127.0.0.1")
BACKEND_PORT = int(os.environ.get("CAMPUS_PORT", "21035"))
