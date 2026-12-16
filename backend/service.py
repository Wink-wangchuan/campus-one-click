# -*- coding: utf-8 -*-
"""
service.py —— 真实后端 HTTP 服务（标准库实现，零依赖）
================================================================
【这个服务和 server.py 有什么区别】
  server.py   —— 演示服务：给网页提供 /api/chat，数据写文件，只为"把流程演示出来"。
  service.py  —— 真后端：一套 REST 接口 + 数据库，别的程序（网页、小程序、队友的项目、
                  AgentArts 的插件）都能调，服务重启后数据还在。

【接口清单】（全部返回 JSON，UTF-8）
  健康与统计
    GET  /api/health                       服务与数据库状态
    GET  /api/stats                        各表行数 + 数据概览
  知识库
    GET  /api/kb/docs                      文档清单
    GET  /api/kb/search?q=空调&category=后勤  检索（BM25，与演示版同一套算法）
  政策
    GET  /api/policies                     政策清单（含条件/材料/出处）
    POST /api/decision  {"profile":{...}}   资格判定（规则引擎，结论带出处，画像脱敏留痕）
  工单
    POST /api/tickets                      建单
    GET  /api/tickets?status=&limit=       工单列表
    GET  /api/tickets/<工单号>              工单详情（含状态流转）
    POST /api/tickets/<工单号>/status       改状态（已受理→派单中→已完工）
    POST /api/tickets/<工单号>/rate         完工评价（1-5 星 + 文字，只评一次）
  智能体与观测
    POST /api/chat  {"question","image_path","profile"}  走完整智能体，trace 落库
    GET  /api/traces?limit=                最近调用链
    GET  /api/metrics                      指标（从库里算，重启不丢）
  评估
    POST /api/eval  {"limit": 25}          跑评测集并保存结果
    GET  /api/eval/runs                    历史评估记录
  照片
    POST /api/upload {"filename","data_b64"} 存照片 + 记录元数据（对应 OBS）
    GET  /uploads/<文件名>                    回看已上传的照片
  前端界面（backend/ui/，整个系统的界面，挂在根路径下）
    GET  /                                 系统界面首页（总览）
    GET  /chat.html /repair.html …         界面各页：问答/报修/工单/判定/知识库/观测
    GET  /assets/base.css /assets/app.js   样式与公共脚本
    GET  /status                           朴素状态页（运维看一眼各表行数用）

【为什么用标准库而不是 FastAPI】
  1) 服务器上不用 pip install：Debian/Ubuntu 自带 python3 就能起服务（我们已经实测）。
  2) 演示环境/答辩现场网络不可靠时，能不能跑起来比"框架先不先进"重要得多。
  3) 需要换 FastAPI 时，只要把这里的路由搬过去即可，业务代码（store.py）一行不用改。
================================================================
"""

import base64
import binascii
import gzip
import hashlib
import hmac
import json
import os
import re
import tempfile
import threading
import uuid
from datetime import datetime
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, quote

from config import BACKEND_HOST, BACKEND_PORT, STORAGE_BACKEND, UPLOAD_DIR, DB_FILE
from backend import auth, db, store, pilot


def _presentation_aliases():
    # 部署环境私有映射。原始身份和账号不随作品分发。
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "keys", "presentation.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


_PRESENTATION_ALIASES = _presentation_aliases()
_DISPLAY_FIELDS = {"question", "answer", "answer_body", "doc", "section", "text", "title",
                   "source", "sources", "amount", "description", "reason", "summary", "preview"}


def _for_display(value, field=None):
    """对展示文本应用匿名别名，保留原始业务记录、用户标识和反馈凭据。"""
    if not _PRESENTATION_ALIASES:
        return value
    if isinstance(value, dict):
        return {key: _for_display(item, key) for key, item in value.items()}
    if isinstance(value, list):
        return [_for_display(item, field) for item in value]
    if isinstance(value, str) and field in _DISPLAY_FIELDS:
        for raw, alias in _PRESENTATION_ALIASES.items():
            value = value.replace(raw, alias)
    return value


# 主控智能体（进程内单例：构建一次，之后复用；构建时会加载知识库/工具）
_ROUTER = None
_router_lock = threading.Lock()
MAX_PHOTO_BYTES = 8 * 1024 * 1024
MAX_API_BYTES = 64 * 1024

# 公开注册/找回密码的简单限流（进程内，重启清零；公网演示足够用）
_register_hits = {}
_hits_lock = threading.Lock()
REGISTER_LIMIT = 5          # 每 IP 每小时最多注册 5 次
FORGOT_LIMIT = 10           # 每 IP 每小时最多提交 10 次找回申请
RATE_WINDOW = 3600


def _rate_allow(bucket: str, ip: str, limit: int) -> bool:
    key = bucket + "|" + (ip or "-")
    now_ts = datetime.now().timestamp()
    with _hits_lock:
        hits = [t for t in _register_hits.get(key, []) if now_ts - t < RATE_WINDOW]
        if len(hits) >= limit:
            _register_hits[key] = hits
            return False
        hits.append(now_ts)
        _register_hits[key] = hits
        if len(_register_hits) > 4096:
            cutoff = now_ts - RATE_WINDOW
            for k in list(_register_hits):
                if not _register_hits[k] or _register_hits[k][-1] < cutoff:
                    _register_hits.pop(k, None)
        return True


def api_register(body: dict, client_ip: str = "") -> dict:
    """公开注册：先建 pending 账号，管理员审批并分配角色后才能登录。"""
    user_id = read_text(body, "user_id", 40, required=True).strip()
    name = read_text(body, "name", 40, required=True)
    dept = read_text(body, "dept", 80)
    password = body.get("password") or ""
    if not isinstance(password, str) or len(password) > 128:
        raise RequestError("密码格式不正确")
    if not re.fullmatch(r"[A-Za-z0-9_.\-]{4,32}", user_id):
        return {"error": "账号需为 4-32 位字母、数字、下划线或点"}
    if not _rate_allow("register", client_ip, REGISTER_LIMIT):
        return {"error": "注册过于频繁，请稍后再试"}
    problem = auth.password_problem(password)
    if problem:
        return {"error": problem}
    if store.get_user(user_id):
        return {"error": "该账号已存在，请直接登录或联系管理员"}
    salt, digest, iters = auth.hash_password(password)
    store.create_pending_user(user_id, name, dept, salt, digest, iters)
    return {"ok": True, "message": "注册成功，请等待管理员审批；审批通过后即可登录。"}


def api_forgot_password(body: dict, client_ip: str = "") -> dict:
    """忘记密码：不泄露账号是否存在，只落一条待管理员处理的申请。"""
    user_id = read_text(body, "user_id", 40, required=True).strip()
    note = read_text(body, "note", 300)
    if not _rate_allow("forgot", client_ip, FORGOT_LIMIT):
        return {"error": "提交过于频繁，请稍后再试"}
    user = store.get_user(user_id)
    if user and not user.get("disabled") and (user.get("status") or "active") == "active":
        if not store.has_pending_request(user_id, "reset"):
            store.create_account_request(user_id, "reset", note)
    return {"ok": True, "message": "如果账号存在，重置申请已提交，请联系管理员处理。"}


def api_approve_user(user_id: str, body: dict, actor: dict) -> dict:
    role = read_text(body, "role", 10, required=True)
    if role not in auth.ROLES:
        return {"error": "角色只能是 学生/教师/维修工/管理员"}
    if not store.get_user(user_id):
        return {"error": "账号不存在"}
    store.set_user_role(user_id, role)
    store.set_user_status(user_id, "active")
    store.delete_user_sessions(user_id)
    return {"ok": True, "user_id": user_id, "role": role}


def api_change_role(user_id: str, body: dict) -> dict:
    role = read_text(body, "role", 10, required=True)
    if role not in auth.ROLES:
        return {"error": "角色只能是 学生/教师/维修工/管理员"}
    if not store.set_user_role(user_id, role):
        return {"error": "账号不存在"}
    store.delete_user_sessions(user_id)
    return {"ok": True, "user_id": user_id, "role": role}


def api_reject_user(user_id: str) -> dict:
    if not store.set_user_status(user_id, "rejected"):
        return {"error": "账号不存在"}
    store.delete_user_sessions(user_id)
    return {"ok": True, "user_id": user_id}


def api_resolve_request(req_id: int, body: dict, actor: dict) -> dict:
    action = read_text(body, "action", 10, required=True)
    req = store.get_account_request(req_id)
    if not req or req.get("status") != "pending":
        return {"error": "申请不存在或已处理"}
    if action == "reject":
        store.finish_account_request(req_id, "rejected", actor["user_id"])
        return {"ok": True}
    if action != "reset":
        return {"error": "action 只能是 reset 或 reject"}
    user = store.get_user(req["user_id"])
    if not user:
        return {"error": "账号不存在"}
    password = auth.gen_password()
    salt, digest, iters = auth.hash_password(password)
    store.update_user_password(user["user_id"], salt, digest, iters)
    store.delete_user_sessions(user["user_id"])
    store.finish_account_request(req_id, "done", actor["user_id"])
    return {"ok": True, "user_id": user["user_id"], "password": password}


class RequestError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def read_text(data, key, limit, *, required=False, default=""):
    value = data.get(key, default)
    if not isinstance(value, str):
        raise RequestError(f"{key} 必须是文本")
    value = value.strip()
    if required and not value:
        raise RequestError(f"请填写 {key}")
    if len(value) > limit:
        raise RequestError(f"{key} 最多 {limit} 个字符")
    return value


def read_int(value, key, minimum, maximum):
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise RequestError(f"{key} 必须是整数")
    try:
        n = int(value)
    except ValueError:
        raise RequestError(f"{key} 必须是整数") from None
    if not minimum <= n <= maximum:
        raise RequestError(f"{key} 需在 {minimum} 到 {maximum} 之间")
    return n


def read_profile(body):
    from decision import PROFILE_FIELDS

    profile = body.get("profile")
    if profile is None:
        return {}
    if not isinstance(profile, dict):
        raise RequestError("profile 应为字段与数值组成的对象")
    fields = {field["key"]: field for field in PROFILE_FIELDS}
    for key, value in profile.items():
        field = fields.get(key)
        if not field:
            raise RequestError(f"未知画像字段 {key}")
        kind = field["type"]
        valid = {
            "int": type(value) is int,
            "float": type(value) in (int, float) and abs(value) <= 1_000_000,
            "bool": type(value) is bool,
            "str": isinstance(value, str) and len(value) <= 30,
        }[kind]
        if not valid:
            raise RequestError(f"「{field['label']}」的格式不正确")
        bounds = {"grade": (1, 4), "avg_score": (0, 100), "gpa_rank_pct": (0.01, 100),
                  "comprehensive_rank_pct": (0.01, 100),
                  "gpa": (0, 10), "failed_courses": (0, 200)}.get(key)
        if bounds and not bounds[0] <= value <= bounds[1]:
            raise RequestError(f"「{field['label']}」需在 {bounds[0]} 到 {bounds[1]} 之间")
    return profile


def ticket_scope(user: dict):
    """工单可见范围：能看全校的返回 None，否则只看本人。"""
    return None if auth.can(user, "ticket.view_all") else user["user_id"]


def ticket_response(ticket: dict, user: dict = None) -> dict:
    result = {k: v for k, v in ticket.items() if k != "owner_id"}
    if result.get("image_path"):
        name = upload_filename(result["image_path"])
        result["image_path"] = name if user is None or can_read_upload(user, name) else ""
    # 教师可查看全校工单进度，但联系方式属于学生隐私，只对受理台/维修工可见
    if user and user.get("role") == "教师" and result.get("contact"):
        result["contact"] = "仅受理台可见"
    if result.get("status") in store.TICKET_TRANSITIONS:
        result["next_statuses"] = store.TICKET_TRANSITIONS[result["status"]]
    return result


def upload_filename(path: str) -> str:
    return path.replace("\\", "/").rsplit("/", 1)[-1]


def can_read_upload(user, name: str) -> bool:
    """列表和照片下载沿用同一访问规则，查看工单不代表可查看照片。"""
    if name != upload_filename(name) or os.path.splitext(name)[1].lower() not in {
            ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}:
        return False
    path = os.path.join(os.path.abspath(UPLOAD_DIR), name)
    if os.path.dirname(os.path.realpath(path)) != os.path.realpath(UPLOAD_DIR) or not os.path.isfile(path):
        return False
    return auth.can(user, "ops.view") or bool(store.get_upload(stored_path=path, owner_id=user["user_id"]))


def resolve_upload(body, user):
    owner_id = user["user_id"]
    if "upload_id" in body and body["upload_id"] is not None:
        upload_id = read_int(body["upload_id"], "upload_id", 1, 2**63 - 1)
        upload = store.get_upload(upload_id=upload_id, owner_id=owner_id)
    else:
        path = read_text(body, "image_path", 512)
        if not path:
            return None
        upload = store.get_upload(stored_path=os.path.join(os.path.abspath(UPLOAD_DIR),
                                                            upload_filename(path)), owner_id=owner_id)
    if not upload:
        raise RequestError("找不到本账号上传的照片，请重新上传", 404)
    if (upload.get("vision") or {}).get("backend") == "material":
        raise RequestError("申请附件不能用于报修，请单独选择故障照片")
    path = os.path.realpath(upload["stored_path"])
    if os.path.dirname(path) != os.path.realpath(UPLOAD_DIR) or not os.path.isfile(path):
        raise RequestError("照片文件已失效，请重新上传", 404)
    return upload


def get_router():
    """懒加载主控智能体。第一次请求时构建（避免服务启动就吃满 CPU）。"""
    global _ROUTER
    if _ROUTER is None:
        with _router_lock:
            if _ROUTER is None:
                from agents import build_router
                _ROUTER = build_router()
    return _ROUTER


# ======================================================================
# 一、业务处理函数（每个接口一个函数，方便单独测试）
# ======================================================================
def api_health(logged_in: bool = False, admin: bool = False) -> dict:
    """
    健康检查。未登录时只回"活着"，登录后才回数据库路径等细节 ——
    服务状态对运维有用，但没必要把内部路径告诉任何一个能连上的人。
    """
    base = {
        "status": "ok",
        "服务": "校园办事通 · 真实数据后端",
        "时间": store.now(),
        "登录": bool(logged_in),
    }
    if not logged_in:
        return base
    # 登录后连"能看"这一层的身份也一并报出来：接的是哪个模型、密钥存在哪。
    # 只回打码预览（如 oc_sk…1-），明文永远不出保险箱。
    try:
        import keybox
        from vision_plugin import vision_backend_desc
        base["视觉模型"] = vision_backend_desc()
        if admin:
            base["凭据保险箱"] = keybox.status_text()
    except Exception:
        base["视觉模型"] = "暂不可用"
    base.update({
        "存储后端": STORAGE_BACKEND,
        "数据库存在": os.path.exists(DB_FILE),
    })
    if admin:
        base["数据库"] = DB_FILE
    return base


def api_stats(owner_id: str = None) -> dict:
    """数据概览：状态页顶部那一排统计就是它。"""
    kb = store.kb_overview()
    stats = {
        "各表行数": db.counts() if owner_id is None else {
            "kb_chunks": kb["片段数"], "policies": len(store.list_policies())},
        "知识库": kb,
        "工单": store.ticket_stats(owner_id),
        "指标": store.metrics(),
        "存储后端": STORAGE_BACKEND,
    }
    if owner_id is None:
        stats["数据库大小(KB)"] = round(db.db_size_bytes() / 1024, 1)
    return stats


def api_kb_search(query: str, category: str = None, top_k: int = None) -> dict:
    return store.search(query, category=category, top_k=top_k)


def api_decision(body: dict) -> dict:
    """
    资格判定：用库里的政策规则跑一遍，并把结果留痕（画像掩码后入库）。
    这里刻意不走大模型——"能算"这层的结论必须可复现：
    同样的输入永远给同样的判定，这是评估器能把它测住的前提。
    """
    from decision import decide
    profile = read_profile(body)
    question = read_text(body, "question", 1200)
    if not profile and not question:
        raise RequestError("请填写至少一个条件，或描述你的情况")
    outcome = decide(question, profile, keyword=read_text(body, "keyword", 100))
    merged = outcome.pop("profile")
    outcome["decision_id"] = store.save_decision(merged, decision_record(outcome), len(outcome["answer"]))
    if merged:
        from backend.recommendations import summarize
        outcome["recommendations"] = summarize(outcome)
    outcome["profile_used"] = {k: "*" for k in merged}
    outcome["留痕"] = "已保存判定记录，未保存原始问题"
    return outcome


def decision_record(outcome):
    return {**{status: [{"policy": item} for item in outcome["details"][status]]
               for status in ("eligible", "blocked", "need_info")},
            "conflicts": outcome["conflicts"]}


def api_create_ticket(body: dict, user: dict) -> dict:
    fields = {key: read_text(body, key, limit, required=True)
              for key, limit in (("location", 120), ("category", 30), ("description", 1500))}
    upload = resolve_upload(body, user)
    vision = (upload["vision"] or {}) if upload else {}
    request_id = read_text(body, "request_id", 80)
    # 表单中明确确认的紧急度优先。保留原始识别结果用于对照。
    urgency = read_text(body, "urgency", 10, default=vision.get("urgency") or "一般")
    if urgency not in {"一般", "紧急"}:
        raise RequestError("紧急度应为「一般」或「紧急」")
    rec = store.create_ticket(
        **fields, contact=read_text(body, "contact", 100), urgency=urgency,
        source="photo" if upload else "text", image_path=upload["stored_path"] if upload else "",
        vision=vision, owner_id=user["user_id"],
        request_id=f"photo:{upload['id']}" if upload else (f"form:{request_id}" if request_id else None))
    return {"ok": True, "ticket": ticket_response(rec)}


# 每次进程启动生成独立盐值，平台会话中不传账号、学号或浏览器原始标识。
_SESSION_SALT = os.urandom(32)


def _chat_session(body, user):
    conversation = read_text(body, "conversation_id", 64)
    if not user or not conversation:
        return ""  # 未指定对话的客户端、脚本和评测每次使用独立会话
    owner = user["user_id"]
    scope = json.dumps([owner, conversation], ensure_ascii=False).encode()
    return "campus-" + hmac.new(_SESSION_SALT, scope, hashlib.sha256).hexdigest()[:32]


def api_chat(body: dict, user: dict = None) -> dict:
    """
    完整智能体链路：意图识别 → 安全审核 → （图像理解 / 知识库 / 规则推理）→ 插件 → 回答。
    同时做两件"真后端"该做的事：
      1) trace 落库（观测指标重启不丢）
      2) 如果这次是决策类请求，把画像掩码后留痕（合规）
    """
    question = read_text(body, "question", 4000)
    upload = resolve_upload(body, user) if user else None
    image_path = upload["stored_path"] if upload else ""
    profile = read_profile(body)
    if not question and image_path:
        question = "宿舍设施坏了，帮我看看"
    if not question:
        return {"error": "question 不能为空"}

    repair = {"owner_id": user["user_id"] if user else None,
              "lookup_owner": ticket_scope(user) if user else None,
              "location": read_text(body, "location", 120),
              "description": read_text(body, "description", 1500),
              "vision": upload["vision"] if upload else None,
              "request_id": f"photo:{upload['id']}" if upload else None}
    from backend import conversation
    from observability import span_observer, answer_observer
    session = _chat_session(body, user)
    remember = bool(session and body.get("remember") is True and not image_path)
    context, reused = {}, ""
    cloud_session = session
    if remember:
        turn, previous = conversation.start_turn(session)
        question, profile, context, reused = conversation.resolve(
            question, profile, previous, fast=body.get("mode") == "auto")
        cloud_session = previous.get("cloud") if reused else None
        cloud_session = cloud_session or "campus-" + uuid.uuid4().hex
        context["cloud"] = cloud_session
        repair["local_decision"] = True
    req_id = read_text(body, "request_id", 64)
    key = (user["user_id"], req_id) if user and req_id else None
    steps, observe = conversation.begin(key)
    token = span_observer.set(observe)
    stream_token = answer_observer.set((lambda text: conversation.append(key, text)) if key else None)
    try:
        resp = get_router().answer(question, contact=read_text(body, "contact", 100),
                                   image_path=image_path, profile=profile, repair=repair,
                                   no_ticket=bool(body.get("no_ticket")),
                                   session_id=cloud_session,
                                   fast=body.get("mode") == "auto" and not profile and not image_path)
    finally:
        answer_observer.reset(stream_token)
        span_observer.reset(token)
        first_ms = conversation.snapshot(key).get("first_ms")
        conversation.finish(key)
    resp["steps"] = steps
    if first_ms is not None and resp.get("provider") == "agentarts":
        resp["first_ms"] = first_ms
        for step in resp.get("trace_record", {}).get("spans", []):
            if step.get("name") == "大模型节点":
                step.setdefault("attrs", {})["first_ms"] = first_ms
    if remember:
        # 新版聊天组件只展示白名单步骤，无需返回内部检索上下文和节点属性。
        resp.pop("context", None)
        resp.pop("spans", None)
        for step in steps:
            if (step["label"] == "匹配办理清单" and (resp.get("mcp") or {}).get("status") == "unavailable"
                    or step["label"] == "生成回答" and resp.get("degraded")):
                step["status"] = "fallback"
        if resp.get("branch") == "dialogue" and resp["dialogue"] not in ("bye", "reset"):
            # 寒暄不覆盖上次办理的事项、资格条件和云端会话。
            conversation.save(session, previous, turn)
        elif resp.get("branch") in ("knowledge", "faq", "aid_amount", "decision") and not resp.get("degraded"):
            context["turn"] = turn
            if context.get("expanded"):
                resp["expanded_question"] = context.pop("expanded")
            conversation.save(session, context, turn)
            if context.get("fields") and resp.get("decision"):
                resp["handoff"] = turn
            resp["topic"] = context.get("topic", "")
            resp["continued"] = reused
        else:
            conversation.save(session, {}, turn)

    # 观测落库（服务重启后 /api/metrics 仍然算得出来）
    tr = resp.pop("trace_record", None)
    if tr:
        store.save_trace(tr)
        if (user and body.get("mode") in ("auto", "detail") and resp.get("answer")
                and resp.get("branch") in ("knowledge", "faq", "aid_amount", "decision")):
            resp["feedback"] = {"receipt": pilot.receipt(user, resp["trace_id"]),
                                "cohort": pilot.cohort(user)}
    # 决策类请求留痕（画像脱敏，与 policy_rules 的判定结果一致）
    if resp.get("decision"):
        d = resp["decision"]
        store.save_decision(profile, decision_record(d), len(resp.get("answer") or ""))
    if resp.get("ticket"):
        resp["ticket"] = ticket_response(resp["ticket"])
    for key in ("tool_outputs", "trace_question", "verification_context"):
        resp.pop(key, None)
    return resp


def api_eval(body: dict) -> dict:
    """
    跑评估：从数据库读评测集 → 逐条执行 → 结果入库。
    为什么要入库：评估结果要能对比（这次改完通过率是涨了还是掉了），
    只打印在终端里的评估报告过两天就找不到了。
    """
    if body.get("suite") == "regression":
        from backend.regression import run
        report = run()
        report["运行时间"] = store.now()
        report["run_id"] = store.save_eval_run(report)
        return report
    from evaluation import EvalCase, EVALUATORS
    cases_raw = db.query("SELECT payload_json FROM eval_cases ORDER BY case_id")
    if not cases_raw:
        return {"error": "评测集为空，请先执行 python -m backend.cli seed"}
    limit = read_int(body.get("limit", len(cases_raw)), "limit", 1, 1000)
    cases = [EvalCase(**json.loads(r["payload_json"])) for r in cases_raw[:limit]]

    router = get_router()
    results, by_cat, by_evaluator = [], {}, {}
    for case in cases:
        resp = router.answer(case.question, image_path=case.image_path or "", profile=case.profile,
                             repair={"simulate": True})
        row = {"id": case.id, "category": case.category, "question": case.question,
               "branch": resp.get("branch"), "agent": resp.get("agent"), "evaluators": {}}
        all_ok = True
        for name, fn in EVALUATORS:
            try:
                ok, detail = fn(case, resp)
            except Exception as e:                      # 评估器自身异常也算不通过（避免静默漏测）
                ok, detail = False, f"评估器异常：{e}"
            row["evaluators"][name] = {"通过": bool(ok), "说明": detail}
            by_evaluator.setdefault(name, [0, 0])
            by_evaluator[name][0] += 1
            by_evaluator[name][1] += 1 if ok else 0
            all_ok = all_ok and bool(ok)
        row["passed"] = all_ok
        by_cat.setdefault(case.category, [0, 0])
        by_cat[case.category][0] += 1
        by_cat[case.category][1] += 1 if all_ok else 0
        results.append(row)

    passed = sum(1 for r in results if r["passed"])
    report = {
        "运行时间": store.now(),
        "用例数": len(results), "通过数": passed,
        "总体通过率": round(100.0 * passed / len(results), 1) if results else 0.0,
        "按类别通过率": {k: round(100.0 * v[1] / v[0], 1) for k, v in by_cat.items()},
        "评估器通过率": {k: round(100.0 * v[1] / v[0], 1) for k, v in by_evaluator.items()},
        "明细": results,
    }
    run_id = store.save_eval_run(report)
    report["run_id"] = run_id
    return report


def api_upload(body: dict, user: dict) -> dict:
    """校验照片并保存一次识别结果，供后续受理复用。"""
    max_base64 = ((MAX_PHOTO_BYTES + 2) // 3) * 4
    encoded = read_text(body, "data_b64", max_base64, required=True)
    name = upload_filename(read_text(body, "filename", 200, default="photo.jpg"))
    hint = read_text(body, "hint_text", 4000)
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise RequestError("照片编码无效，请重新选择文件") from None
    if len(data) > MAX_PHOTO_BYTES:
        raise RequestError("照片应小于或等于 8 MB", 413)
    if data.startswith(b"\x89PNG\r\n\x1a\n") and data[12:16] == b"IHDR" and len(data) >= 45:
        ext = ".png"
    elif data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9") and len(data) >= 20:
        ext = ".jpg"
    elif len(data) >= 20 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        ext = ".webp"
    else:
        raise RequestError("请选择有效的 JPG、PNG 或 WebP 照片", 415)
    material = body.get("purpose") == "material"
    if "material_kind" in body or (material and body.get("preview_only") is True):
        from backend import materials
        kind = read_text(body, "material_kind", 32, required=True)
        if kind not in materials.KINDS or body.get("preview_only") is not True:
            raise RequestError("请选择有效的预审材料类型")
        return {"ok": True, "preview_only": True, "review": materials.review(kind, encoded, ext)}
    from vision_plugin import analyze_fault_image
    if body.get("preview_only") is True:
        # 识别体验不写附件表，不传文件名和表单提示，也不生成可建单的上传编号。
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "preview" + ext)
            with open(path, "wb") as f:
                f.write(data)
            return {"ok": True, "preview_only": True, "vision": analyze_fault_image(path)}
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    filename = uuid.uuid4().hex + ext
    path = os.path.join(os.path.abspath(UPLOAD_DIR), filename)
    file = open(path, "xb")
    try:
        with file as f:
            f.write(data)
        vision = ({"backend": "material", "need_confirm": True} if material
                  else analyze_fault_image(path, f"{hint} {name}"))
        upload_id = store.record_upload(name, path, len(data), hashlib.sha256(data).hexdigest(),
                                        owner_id=user["user_id"], vision=vision)
    except Exception:
        os.unlink(path)
        raise
    return {"ok": True, "upload_id": upload_id, "image_path": filename,
            "image_url": "/uploads/" + filename, "bytes": len(data), "vision": vision}


# ======================================================================
# 一点五、前端界面（backend/ui/）——整个系统的界面，静态文件直接由本服务发出去
# ======================================================================
# 为什么界面文件不内嵌成 Python 字符串：
#   1) 改界面只改 .html/.css/.js，不用碰后端代码，也不容易把引号转义搞坏；
#   2) 前端能独立被审阅（评委/队友可以直接打开文件看，而不是从代码里抠 HTML）。
UI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")

# 不需要登录就能访问的读接口（健康检查 + 当前身份查询）
# 其余接口一律要求登录：数据是学校的，不该挂在内网就谁都能看。
PUBLIC_GET_API = ("/api/health", "/api/me")
ADMIN_GET_API = {"/api/login_events", "/api/users", "/api/sessions",
                 "/api/traces", "/api/eval/runs", "/api/decisions", "/api/uploads",
                 "/api/account_requests", "/api/pilot"}

# 只发这些后缀，别的（.py/.sql/.db）一律 404 —— 静态文件服务最常见的漏洞就是路径穿越
_MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".ico": "image/x-icon",
}

_TEXTUAL_EXT = {".html", ".css", ".js", ".json", ".svg"}
_STATIC_CACHE_MAX = 64
_static_cache = {}


class StaticFile:
    def __init__(self, body, mime, info, textual):
        self.body = body
        self.mime = mime
        self.mtime = info.st_mtime
        self.etag = f'W/"{info.st_mtime_ns:x}-{info.st_size:x}"'
        self.textual = textual
        self.compressed = None

    def gzipped(self):
        if self.compressed is None:
            self.compressed = gzip.compress(self.body, compresslevel=6, mtime=0)
        return self.compressed


def read_static(base: str, rel: str):
    """
    安全地读一个静态文件。返回 StaticFile 或 None（不存在/不允许）。
    安全两点：① 解析后的绝对路径必须在 base 目录内（挡 ../../etc/passwd）；
             ② 后缀必须在白名单里（挡 /ui/db.py 这类源码泄露）。
    """
    base_abs = os.path.realpath(base)
    full = os.path.realpath(os.path.join(base_abs, rel.lstrip("/\\")))
    if not full.startswith(base_abs + os.sep):
        return None
    ext = os.path.splitext(full)[1].lower()
    if ext not in _MIME or not os.path.isfile(full):
        return None
    try:
        info = os.stat(full)
    except OSError:
        return None
    key = (full, info.st_mtime_ns, info.st_size)
    got = _static_cache.get(key)
    if got is None:
        try:
            with open(full, "rb") as f:
                got = StaticFile(f.read(), _MIME[ext], info, ext in _TEXTUAL_EXT)
        except OSError:
            return None
        if base == UI_DIR:
            if len(_static_cache) >= _STATIC_CACHE_MAX:
                _static_cache.clear()
            _static_cache[key] = got
    return got


def ui_available() -> bool:
    """界面文件在不在（预检用：缺失时给一句人话，而不是 404 让人猜）。"""
    return os.path.isfile(os.path.join(UI_DIR, "index.html"))


# ======================================================================
# 二、状态页（朴素浅色 + 真表格；故意不做花哨样式）
# ======================================================================
def render_status_page() -> str:
    stats = api_stats()
    counts = stats["各表行数"]
    kb = stats["知识库"]
    tk = stats["工单"]
    mt = stats["指标"]

    def cells(*values):
        return "<tr>" + "".join(f"<td>{escape(str(value))}</td>" for value in values) + "</tr>"

    def table(d: dict) -> str:
        rows = "".join(cells(k, v) for k, v in d.items())
        return f"<table class='kv'>{rows}</table>"

    tickets = store.list_tickets(limit=10)
    trows = "".join(
        cells(t["ticket_id"], t["location"], t["category"], t["urgency"], t["status"], t["created_at"])
        for t in tickets) or "<tr><td colspan='6'>暂无工单</td></tr>"

    traces = store.list_traces(limit=8)
    lrows = "".join(
        cells(t["trace_id"], t["agent"], t["branch"], t["total_ms"],
              "是" if t["question_masked"] else "否")
        for t in traces) or "<tr><td colspan='5'>暂无调用记录</td></tr>"

    decisions = store.list_decisions(limit=5)
    drows = "".join(
        cells(d["created_at"], "、".join(d.get("eligible") or []) or "—",
              json.dumps(d.get("profile_masked") or {}, ensure_ascii=False))
        for d in decisions) or "<tr><td colspan='3'>暂无决策记录</td></tr>"

    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>校园办事通 · 数据后端</title>
<style>
 body {{ font-family: "Microsoft YaHei", system-ui, sans-serif; margin: 0; padding: 16px;
        background: #f4f4f2; color: #222; font-size: 14px; }}
 h1 {{ font-size: 17px; margin: 0 0 4px; }}
 .sub {{ color: #666; font-size: 12px; margin-bottom: 14px; }}
 .grid {{ display: flex; flex-wrap: wrap; gap: 14px; align-items: flex-start; }}
 .panel {{ background: #fff; border: 1px solid #ddd; padding: 10px 12px; min-width: 280px; }}
 .panel h2 {{ font-size: 13px; margin: 0 0 8px; font-weight: 600; }}
 table.kv, table.data {{ border-collapse: collapse; width: 100%; font-size: 12px; }}
 table.kv td {{ border-bottom: 1px solid #eee; padding: 3px 2px; }}
 table.kv td:first-child {{ color: #666; width: 55%; }}
 table.data th, table.data td {{ border: 1px solid #ddd; padding: 4px 6px; text-align: left; }}
 table.data th {{ background: #f7f7f5; font-weight: 600; }}
 code {{ background: #f0f0ee; padding: 1px 4px; }}
</style></head><body>
<h1>校园办事通 · 真实数据后端</h1>
<div class="sub">存储：<code>{escape(stats['存储后端'])}</code>　数据库：<code>{escape(DB_FILE)}</code>
　大小 {stats['数据库大小(KB)']} KB　时间 {store.now()}</div>
<div class="grid">
  <div class="panel"><h2>各表行数</h2>{table(counts)}</div>
  <div class="panel"><h2>知识库</h2>{table(kb)}</div>
  <div class="panel"><h2>工单统计</h2>{table(tk)}</div>
  <div class="panel"><h2>运行指标（来自 traces 表）</h2>{table(mt)}</div>
</div>
<div class="panel" style="margin-top:14px"><h2>最近工单</h2>
<table class="data"><tr><th>工单号</th><th>地点</th><th>类型</th><th>紧急度</th><th>状态</th><th>创建时间</th></tr>
{trows}</table></div>
<div class="panel" style="margin-top:14px"><h2>最近调用（Trace）</h2>
<table class="data"><tr><th>Trace</th><th>处理者</th><th>分支</th><th>耗时(ms)</th><th>问题已脱敏</th></tr>
{lrows}</table></div>
<div class="panel" style="margin-top:14px"><h2>最近决策（画像已掩码）</h2>
<table class="data"><tr><th>时间</th><th>判定符合</th><th>入库画像</th></tr>
{drows}</table></div>
</body></html>"""


# ======================================================================
# 三、HTTP 路由
# ======================================================================
class Handler(BaseHTTPRequestHandler):
    server_version = "CampusAgentBackend/1.1"

    def finish(self):
        try:
            super().finish()
        finally:
            db.close_connection()

    # ---------- 基础工具 ----------
    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8",
              extra=None):
        """统一出口。extra 用来补额外响应头（例如登录成功时下发 Cookie）。"""
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if code != 304:
            self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        # 防点击劫持：本系统不允许被任何第三方页面用 iframe 套壳（登录页也不行）
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Content-Security-Policy", "frame-ancestors 'self'; base-uri 'self'; form-action 'self'")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        headers = list(extra or [])
        if not any(k.lower() == "cache-control" for k, _ in headers):
            headers.append(("Cache-Control", "no-store"))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _send_static(self, file: StaticFile, cache="private, no-cache"):
        headers = [("Cache-Control", cache)]
        body = file.body
        if cache != "no-store":
            headers.extend([("ETag", file.etag), ("Last-Modified", self.date_time_string(file.mtime))])
        if file.textual and len(body) >= 1024:
            headers.append(("Vary", "Accept-Encoding"))
            if any(c.strip().lower() == "gzip" for c in self.headers.get("Accept-Encoding", "").split(",")):
                body = file.gzipped()
                headers.append(("Content-Encoding", "gzip"))
        if cache != "no-store" and self.headers.get("If-None-Match") == file.etag:
            return self._send(304, b"", file.mime,
                              extra=[item for item in headers if item[0] != "Content-Encoding"])
        return self._send(200, body, file.mime, extra=headers)

    def _json(self, obj, code: int = 200, extra=None):
        self._send(code, json.dumps(_for_display(obj), ensure_ascii=False, default=str).encode("utf-8"),
                   "application/json; charset=utf-8", extra=extra)

    def _redirect(self, to: str):
        """302 跳转（未登录跳登录页、带 /ui/ 前缀的旧地址转新地址都用它）。"""
        self.send_response(302)
        self.send_header("Location", to)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()

    # ---------- 身份 ----------
    def _user(self):
        """当前登录用户：从 Cookie 里的会话令牌解析；未登录/已过期返回 None。

        Java 业务网关（只部署在本机回环地址）携带 X-Campus-Internal 令牌调用内部接口时，
        直接视为内部管理员身份 —— 令牌由环境变量 CAMPUS_INTERNAL_TOKEN 注入，不进代码库。
        例外：内部调用会带上终端用户身份 X-Campus-Actor（"账号|角色"），
        用于数据归属（工单只看自己的、照片只给自己的）；没带才按内部管理员处理。
        """
        internal = os.environ.get("CAMPUS_INTERNAL_TOKEN", "")
        supplied = self.headers.get("X-Campus-Internal", "")
        if (internal and supplied and hmac.compare_digest(supplied, internal)
                and self._client_ip() in ("127.0.0.1", "::1")):
            actor = self.headers.get("X-Campus-Actor", "")
            if actor:
                user_id, _, code = actor.partition("|")
                role = {"TEACHER": "教师", "WORKER": "维修工",
                        "ADMIN": "管理员"}.get(code.upper(), "学生")
                return {"user_id": user_id, "name": user_id, "role": role,
                        "dept": "", "last_login_at": ""}
            return {"user_id": "internal-service", "name": "Java 业务网关",
                    "role": "管理员", "dept": "", "last_login_at": ""}
        return auth.current_user(auth.cookie_token(self.headers.get("Cookie", "")))

    def _client_ip(self) -> str:
        return self.client_address[0] if self.client_address else ""

    def _session_cookie(self, token: str, max_age: int = auth.SESSION_DAYS * 86400):
        secure = "; Secure" if os.environ.get("CAMPUS_SECURE_COOKIE") == "1" else ""
        return [("Set-Cookie",
                 f"{auth.COOKIE_NAME}={token}; Path=/; HttpOnly; SameSite=Lax; "
                 f"Max-Age={max_age}{secure}")]

    def _read_body(self, path) -> dict:
        cap = MAX_API_BYTES
        if path == "/api/upload":
            cap += ((MAX_PHOTO_BYTES + 2) // 3) * 4
        n = read_int(self.headers.get("Content-Length") or 0, "Content-Length", 0, 2**63 - 1)
        if n > cap:
            raise RequestError("请求体过大", 413)
        if not n:
            return {}
        if self.headers.get_content_type() != "application/json":
            raise RequestError("请求体须使用 application/json", 415)
        try:
            body = json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, RecursionError):
            raise RequestError("请求体不是有效的 JSON") from None
        if not isinstance(body, dict):
            raise RequestError("请求体须为 JSON 对象")
        return body

    def _failure(self, exc):
        if isinstance(exc, RequestError):
            return self._json({"error": str(exc)}, exc.status)
        self.log_error("处理请求失败: %s", exc)
        return self._json({"error": "服务暂时无法处理请求，请稍后重试"}, 500)

    def log_message(self, fmt, *args):
        """打印访问日志（部署在服务器上时，journalctl 里能看到谁调了什么）。"""
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {self.address_string()} {fmt % args}",
              flush=True)

    # ---------- 路由 ----------
    def do_OPTIONS(self):
        self._send(204, b"")

    def do_GET(self):
        path, _, qs = self.path.partition("?")
        try:
            params = {k: values[-1] for k, values in parse_qs(qs, max_num_fields=32).items()}
            def limit(default, maximum=100):
                return read_int(params.get("limit", default), "limit", 1, maximum)

            # ---------- 登录 / 注册 / 找回密码：未登录可访问 ----------
            public_pages = {
                "/login.html": "login.html", "/login": "login.html",
                "/register.html": "register.html", "/register": "register.html",
                "/forgot.html": "forgot.html", "/forgot": "forgot.html",
            }
            if path in public_pages:
                if self._user():
                    return self._redirect("/")          # 已登录就别再看登录/注册页
                got = read_static(UI_DIR, public_pages[path])
                if not got:
                    return self._send(500, b"page missing", "text/plain; charset=utf-8")
                return self._send_static(got, "no-store")
            if path in ("/ui", "/ui/") or path.startswith("/ui/"):
                # 兼容带 /ui/ 前缀的写法：重定向到根路径下的同名页面
                return self._redirect("/" + path[4:].lstrip("/"))

            user = self._user()          # 之后所有页面/接口都要用身份

            # ---------- 前端界面（都要先登录）----------
            # 界面文件挂在根路径下（/、/chat.html、/assets/base.css），
            # 这样页面里的相对链接（assets/app.js、chat.html）就能直接对上，地址栏也好看。
            if path == "/" or re.fullmatch(r"/[a-z]+\.html", path):
                if not user:
                    return self._redirect("/login.html?next=" + quote(self.path, safe="/"))
                if auth.page_forbidden(user, path):
                    # 学生打不开的页面：服务端直接跳走，而不是"打开后报错"
                    return self._redirect("/?denied=" + quote(path))
                name = "index.html" if path in ("/", "/index.html") else os.path.basename(path)
                got = read_static(UI_DIR, name)
                if not got:
                    return self._send(404, b"page not found", "text/plain; charset=utf-8")
                return self._send_static(got)
            if path == "/status":
                if not user:
                    return self._redirect("/login.html?next=/status")
                if not auth.can(user, "ops.view"):
                    return self._redirect("/?denied=status")
                return self._send(200, render_status_page().encode("utf-8"),
                                  "text/html; charset=utf-8")
            if path.startswith("/uploads/"):
                # 照片里可能有宿舍内部画面/个人信息，未登录不给看
                if not user:
                    return self._send(403, b"login required", "text/plain; charset=utf-8")
                name = unquote(path[len("/uploads/"):])
                if not can_read_upload(user, name):
                    return self._send(404, b"upload not found", "text/plain; charset=utf-8")
                got = read_static(UPLOAD_DIR, name)
                if not got:
                    return self._send(404, b"upload not found", "text/plain; charset=utf-8")
                return self._send_static(got, "no-store")
            if path.startswith("/assets/"):
                # 样式与脚本里不含任何数据，公开即可（登录页自己也要用）
                got = read_static(UI_DIR, path)
                if got:
                    return self._send_static(got, "public, no-cache")

            # ---------- 接口 ----------
            if path not in PUBLIC_GET_API and not user:
                return self._json({"error": "未登录或登录已过期，请重新登录", "跳转": "/login.html"}, 401)
            if path == "/api/health":
                return self._json(api_health(logged_in=bool(user), admin=auth.can(user, "ops.view")))
            if path == "/api/me":
                # 界面骨架用它画顶栏：返回当前身份（未登录时 user 为 null，不报错）
                return self._json({"user": user})
            if path in ADMIN_GET_API and not auth.can(user, "ops.view"):
                return self._json({"error": "需要管理员身份"}, 403)
            if path == "/api/login_events":
                return self._json({"events": store.list_login_events(limit(30))})
            if path == "/api/users":
                status = params.get("status") or None
                if status not in (None, "active", "pending", "rejected"):
                    return self._json({"error": "status 只能是 active/pending/rejected"}, 400)
                return self._json({"users": store.list_users(status=status)})
            if path == "/api/account_requests":
                return self._json({"requests": store.list_account_requests("pending")})
            if path == "/api/sessions":
                return self._json(store.count_sessions())
            if path == "/api/stats":
                return self._json(api_stats(ticket_scope(user)))
            if path == "/api/kb/docs":
                return self._json({"docs": store.list_docs()})
            if path == "/api/kb/search":
                q = read_text(params, "q", 4000, required=True)
                return self._json(store.search(
                    q, category=params.get("category") or None,
                    top_k=read_int(params["k"], "k", 1, 20) if params.get("k") else None))
            if path == "/api/policies":
                from backend.policy_registry import report
                return self._json({"policies": store.list_policies(), "versions": report(),
                                   "field_labels": store.load_policies_dict().get("field_labels", {})})
            if path == "/api/tickets":
                tickets = store.list_tickets(
                    status=params.get("status") or None,
                    category=params.get("category") or None,
                    limit=limit(50, 200), owner_id=ticket_scope(user), source=params.get("source"))
                return self._json({"tickets": [ticket_response(ticket, user) for ticket in tickets]})
            m = re.fullmatch(r"/api/tickets/([\w\-]+)", path)
            if m:
                t = store.get_ticket(m.group(1).upper(), owner_id=ticket_scope(user))
                return self._json(ticket_response(t, user) if t else {"error": "工单不存在"}, 200 if t else 404)
            if path == "/api/chat/progress":
                from backend.conversation import snapshot
                req_id = read_text(params, "request_id", 64, required=True)
                return self._json(snapshot((user["user_id"], req_id)))
            if path == "/api/pilot":
                return self._json(pilot.summary())
            if path == "/api/traces":
                return self._json({"traces": store.list_traces(limit(50))})
            if path == "/api/metrics":
                return self._json(store.metrics())
            if path == "/api/eval/runs":
                return self._json({"runs": store.list_eval_runs(limit(10))})
            if path == "/api/decisions":
                return self._json({"decisions": store.list_decisions(limit(20))})
            if path == "/api/uploads":
                return self._json({"uploads": store.list_uploads(limit(20))})
            if path == "/api/tools":
                # 已注册工具（插件）清单：界面上"系统组成"用
                from plugins import tool_manifest
                return self._json({"tools": tool_manifest()})
            if path == "/api/agents":
                # 子智能体清单：界面上"系统组成"用（不构建工作流，见 agents.sub_agent_manifest）
                from agents import sub_agent_manifest
                return self._json({"agents": sub_agent_manifest()})
            if path == "/api/profile_fields":
                # 资格判定表单的字段定义：前端按它自动生成表单，后端加字段前端不用改
                from decision import PROFILE_FIELDS
                return self._json({"fields": PROFILE_FIELDS})
            return self._json({"error": "not found", "path": path}, 404)
        except Exception as exc:
            return self._failure(exc)

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            if self.headers.get("Sec-Fetch-Site") in {"cross-site", "same-site"}:
                raise RequestError("请从校园办事通页面发起操作", 403)
            if path == "/api/login":
                body = self._read_body(path)
                password = body.get("password", "")
                if not isinstance(password, str) or len(password) > 256:
                    raise RequestError("密码格式不正确")
                r = auth.login(read_text(body, "user_id", 120), password,
                               self._client_ip(), self.headers.get("User-Agent", ""))
                if not r.get("ok"):
                    return self._json({"error": r.get("error")}, 401)
                return self._json({"ok": True, "user": r["user"]}, 200,
                                  extra=self._session_cookie(r["token"]))
            if path == "/api/logout":
                auth.logout(auth.cookie_token(self.headers.get("Cookie", "")))
                return self._json({"ok": True}, 200, extra=self._session_cookie("", max_age=0))

            # ---------- 公开接口：注册 / 忘记密码 ----------
            if path in ("/api/register", "/api/password/forgot"):
                body = self._read_body(path)
                if path == "/api/register":
                    return self._json(api_register(body, self._client_ip()))
                return self._json(api_forgot_password(body, self._client_ip()))

            # ---------- 其余接口都要登录 ----------
            user = self._user()
            if not user:
                return self._json({"error": "未登录或登录已过期，请重新登录", "跳转": "/login.html"}, 401)

            body = self._read_body(path)
            m = re.fullmatch(r"/api/users/([\w.\-]+)/(approve|reject|role)", path)
            if m:
                if not auth.can(user, "user.manage"):
                    return self._json({"error": "需要管理员身份"}, 403)
                uid, action = m.group(1), m.group(2)
                if action == "approve":
                    return self._json(api_approve_user(uid, body, user))
                if action == "reject":
                    return self._json(api_reject_user(uid))
                return self._json(api_change_role(uid, body))
            m = re.fullmatch(r"/api/account_requests/(\d+)/resolve", path)
            if m:
                if not auth.can(user, "user.manage"):
                    return self._json({"error": "需要管理员身份"}, 403)
                return self._json(api_resolve_request(int(m.group(1)), body, user))
            if path == "/api/feedback":
                outcome = read_text(body, "outcome", 16, required=True)
                if outcome not in ("resolved", "unresolved", "withdraw"):
                    raise RequestError("请选择已解决或仍需帮助")
                try:
                    return self._json(pilot.record(user, read_text(body, "trace_id", 100, required=True),
                                                   read_text(body, "receipt", 64, required=True), outcome))
                except PermissionError:
                    raise RequestError("反馈凭据已失效，请重新提问", 403)
            if path == "/api/chat/conditions":
                from backend.conversation import read
                state = read(_chat_session(body, user))
                if state.get("turn") != read_text(body, "handoff", 64, required=True):
                    raise RequestError("对话条件已经更新或过期，请重新核对", 409)
                return self._json({"profile": state.get("fields", {}), "topic": state.get("topic", "")})
            if path == "/api/chat/reset":
                from backend.conversation import save
                save(_chat_session(body, user), {})
                return self._json({"ok": True})
            if path == "/api/chat":
                result = api_chat(body, user)
                return self._json(result, 400 if result.get("error") else 200)
            if path == "/api/decision":
                return self._json(api_decision(body))
            if path == "/api/tickets":
                return self._json(api_create_ticket(body, user))
            m = re.fullmatch(r"/api/tickets/([\w\-]+)/status", path)
            if m:
                # 状态流转的权限边界：管理员可派单/取消/完工，维修工只能完工
                if not (auth.can(user, "ticket.advance") or auth.can(user, "ticket.complete")):
                    return self._json({"error": f"当前身份（{user['role']}）不能修改工单状态，请用受理台或维修账号操作"}, 403)
                st = read_text(body, "status", 10)
                if st not in store.TICKET_TRANSITIONS:
                    return self._json({"error": "status 只能是 已受理/派单中/已完工/已取消"}, 400)
                if not auth.can(user, "ticket.advance") and st != "已完工":
                    return self._json({"error": "维修工只能把派单中的工单标记为已完工"}, 403)
                result = store.update_ticket_status(m.group(1).upper(), st, read_text(body, "note", 300))
                return self._json(result, result.pop("http_status", 200))
            m = re.fullmatch(r"/api/tickets/([\w\-]+)/rate", path)
            if m:
                # 完工评价：学生只能评自己的单；受理台/管理员可代评（口径留痕）
                result = store.rate_ticket(
                    m.group(1), read_int(body.get("score"), "score", 1, 5),
                    read_text(body, "note", 200), owner_id=ticket_scope(user))
                return self._json(result, result.pop("http_status", 200))
            if path == "/api/eval":
                if not auth.can(user, "ops.view"):
                    return self._json({"error": "需要管理员身份"}, 403)
                return self._json(api_eval(body))
            if path == "/api/upload":
                return self._json(api_upload(body, user))
            return self._json({"error": "not found", "path": path}, 404)
        except Exception as exc:
            return self._failure(exc)


# ======================================================================
# 四、启动
# ======================================================================
def serve(host: str = None, port: int = None, announce: bool = True):
    """启动 HTTP 服务（阻塞）。"""
    host = host or BACKEND_HOST
    port = int(port or BACKEND_PORT)
    db.init_db()                       # 启动先建表（幂等），防止第一次跑就报错
    expired = auth.cleanup_expired()   # 顺手清掉过期会话（不清也不影响正确性，只是表会脏）
    httpd = ThreadingHTTPServer((host, port), Handler)
    if announce:
        n_users = len(store.list_users())
        print("=" * 68)
        print("校园办事通 · 真实数据后端已启动")
        print(f"  系统界面  http://{host}:{port}/          （先登录，再进总览/问答/报修/工单/判定/知识库/观测）")
        print(f"  状态页    http://{host}:{port}/status    （朴素表格，运维看一眼各表行数）")
        print(f"  存储后端  {STORAGE_BACKEND}   数据库 {DB_FILE}")
        print(f"  账号数    {n_users}" + ("" if n_users else "  ← 还没有账号，谁登录不了！用 python3 -m backend.cli user add 建一个"))
        if expired:
            print(f"  已清理过期会话 {expired} 条")
        print(f"  数据概览  {json.dumps(db.counts(), ensure_ascii=False)}")
        if not ui_available():
            print(f"  注意：界面文件缺失（{UI_DIR}）—— 只提供接口与状态页")
        print("  停止服务  Ctrl+C（部署为 systemd 服务时用 systemctl --user stop campus-agent）")
        print("=" * 68, flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    serve()
