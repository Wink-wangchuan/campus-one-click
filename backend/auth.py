# -*- coding: utf-8 -*-
"""
auth.py —— 登录、身份与会话（零第三方依赖）
================================================================
【这个模块负责什么】
  1) 密码怎么存：PBKDF2-HMAC-SHA256 + 每人独立随机盐 + 20 万次迭代。
     只存"盐 + 派生值"，不存明文。数据库文件被拷走也还原不出密码。
  2) 会话怎么发：登录成功后生成一个随机令牌，存 sessions 表（带过期时间），
     通过 HttpOnly Cookie 发给浏览器；服务端每次请求拿令牌查身份。
     为什么不用 JWT：这个系统没有跨服务验签的需求，而"能随时踢人下线"
     （改密码/停用账号即失效）对一个校园系统更重要 —— 会话表天然支持。
  3) 身份怎么用：角色分"学生 / 教师 / 维修工 / 管理员"四种，能力差别写在 can() 里，
     页面藏按钮只是界面礼貌，真正拦截在服务端（否则改个前端就能越权）。
     角色分层参考了 LabWise 实验室预约系统的做法（学生→教师→业务管理员→系统管理员），
     并落成本项目自己的业务闭环：学生报修 → 管理员派单 → 维修工完工。

【口径说明（答辩会被问）】
  · 密码强度：服务端只做长度下限校验；演示账号初始密码随机生成，
    写在服务器本地文件（chmod 600）里，不进代码库、不进聊天记录。
  · 防爆破：同一账号连续失败 5 次锁 5 分钟（进程内计数），
    每次尝试都写 login_events 表，管理员可在"观测与评估"页看到。
  · 本模块只用标准库：hashlib / hmac / secrets / datetime。
================================================================
"""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from backend import store

# ---------------- 参数（改这里就能调策略）----------------
PBKDF2_ITERATIONS = 200_000      # 20 万次；服务器上约 60~100ms，抗暴力破解
SESSION_DAYS = 7                 # 会话有效期
COOKIE_NAME = "campus_session"
MAX_FAILS = 5                    # 连续失败几次锁号
LOCK_MINUTES = 5                 # 锁多久
MIN_PASSWORD_LEN = 6

ROLES = ("学生", "教师", "维修工", "管理员")

# 进程内的失败计数：{账号: [失败次数, 首次失败时间]}
# 为什么不做成表：这是很短的临时状态，重启清零可以接受；
# 多进程/多机部署时应换成 Redis（注释写在这里，免得上线时忘）。
_fails = {}


# ======================================================================
# 一、密码
# ======================================================================
def hash_password(password: str, salt: str = None, iterations: int = PBKDF2_ITERATIONS):
    """
    把明文密码变成 (盐, 派生值, 迭代次数)。
    调用方把这三样存进 users 表；明文用完即丢，不写日志、不落盘。
    """
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                             bytes.fromhex(salt), iterations)
    return salt, dk.hex(), iterations


def verify_password(user: dict, password: str) -> bool:
    """
    校验密码。用 hmac.compare_digest 做常量时间比较，
    避免"比较过程耗时不同"被用来一位一位猜出正确的哈希。
    """
    if not user or not password:
        return False
    try:
        _, expect, _ = hash_password(password, user["pw_salt"], int(user["iterations"]))
    except (KeyError, ValueError):
        return False
    return hmac.compare_digest(expect, user["pw_hash"] or "")


def password_problem(password: str) -> str:
    """返回不合格的原因；合格返回空串（给命令行和接口共用）。"""
    if not password or len(password) < MIN_PASSWORD_LEN:
        return f"密码至少 {MIN_PASSWORD_LEN} 位"
    if password.isdigit():
        return "密码不能是纯数字"
    return ""


def gen_password(n: int = 12) -> str:
    """
    生成一个可读但随机的初始密码（避免 0/O、1/l 这类看着像的字符）。
    用于给演示账号发初始密码；用户登录后可自行修改。
    """
    alphabet = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(n))


# ======================================================================
# 二、会话
# ======================================================================
def _now() -> datetime:
    return datetime.now()


def create_session(user_id: str, client_ip: str = "", user_agent: str = "") -> str:
    """建一条会话记录，返回令牌（写进 Cookie 的那个值）。"""
    token = secrets.token_urlsafe(32)
    store.create_session_row(token, user_id, (client_ip or "")[:64], (user_agent or "")[:180],
                             (_now() + timedelta(days=SESSION_DAYS)).strftime("%Y-%m-%d %H:%M:%S"))
    return token


def current_user(token: str):
    """
    按令牌取当前用户（过期/不存在/账号被停用都返回 None）。
    返回的字典会去掉 pw_salt / pw_hash 两个字段 —— 上层拿不到密码材料。
    """
    if not token:
        return None
    row = store.get_session_row(token)
    if not row:
        return None
    user = store.get_user(row["user_id"])
    if not user or user.get("disabled"):
        store.delete_session_row(token)          # 账号停用 → 现有会话立刻失效
        return None
    return public_user(user)


def logout(token: str) -> None:
    """退出登录：删掉这条会话（只踢当前这台设备）。"""
    if token:
        store.delete_session_row(token)


def cleanup_expired() -> int:
    """清理过期会话（服务启动时跑一次即可；不清也不影响正确性，只是表会变脏）。"""
    return store.delete_expired_sessions()


def cookie_token(cookie_header: str) -> str:
    """
    从请求头 Cookie 里取出会话令牌。
    自己解析而不引 http.cookies：格式简单，且要处理非法输入不抛异常。
    """
    for part in (cookie_header or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == COOKIE_NAME:
            return v.strip()
    return ""


def public_user(user: dict) -> dict:
    """对外可见的用户信息（绝不包含密码材料）。"""
    return {
        "user_id": user["user_id"],
        "name": user["name"],
        "role": user["role"],
        "dept": user.get("dept") or "",
        "last_login_at": user.get("last_login_at") or "",
    }


# ======================================================================
# 三、登录（含失败锁定与审计）
# ======================================================================
def _locked(user_id: str) -> bool:
    rec = _fails.get(user_id)
    if not rec:
        return False
    fails, first = rec
    if fails < MAX_FAILS:
        return False
    # 锁定期过了就放行（重新计数）
    if (_now() - first).total_seconds() > LOCK_MINUTES * 60:
        _fails.pop(user_id, None)
        return False
    return True


def _mark_fail(user_id: str) -> None:
    fails, first = _fails.get(user_id, (0, _now()))
    if (_now() - first).total_seconds() > LOCK_MINUTES * 60:
        fails, first = 0, _now()
    _fails[user_id] = (fails + 1, first)
    # 只用随机账号名刷登录会把这个进程内字典撑大（内存 DoS）：
    # 超过上限时先清掉锁定窗口已过的记录，不清正在锁定的账号。
    if len(_fails) > 4096:
        cutoff = _now() - timedelta(minutes=LOCK_MINUTES)
        for key, (_, started) in list(_fails.items()):
            if started < cutoff:
                _fails.pop(key, None)


def login(user_id: str, password: str, client_ip: str = "", user_agent: str = "") -> dict:
    """
    登录。返回：
      成功 {"ok": True, "token": ..., "user": {...}}
      失败 {"ok": False, "error": "给用户看的一句话"}
    失败原因分三类且都写审计：账号不存在 / 密码错误 / 账号停用 / 失败过多。
    注意：对外文案不区分"账号不存在"和"密码错误"，避免被用来枚举账号。
    """
    user_id = (user_id or "").strip()
    if not user_id or not password:
        return {"ok": False, "error": "请输入账号和密码"}

    if _locked(user_id):
        store.log_login_event(user_id, 0, f"失败次数过多，已锁定 {LOCK_MINUTES} 分钟", client_ip)
        return {"ok": False, "error": f"该账号连续输错多次，请 {LOCK_MINUTES} 分钟后再试"}

    user = store.get_user(user_id)
    if not user:
        _mark_fail(user_id)
        store.log_login_event(user_id, 0, "账号不存在", client_ip)
        return {"ok": False, "error": "账号或密码不正确"}

    if user.get("disabled"):
        store.log_login_event(user_id, 0, "账号已停用", client_ip)
        return {"ok": False, "error": "该账号已停用，请联系管理员"}

    status = user.get("status") or "active"
    if status == "pending":
        store.log_login_event(user_id, 0, "账号待管理员审批", client_ip)
        return {"ok": False, "error": "账号正在等待管理员审批，通过后即可登录"}
    if status == "rejected":
        store.log_login_event(user_id, 0, "注册申请已驳回", client_ip)
        return {"ok": False, "error": "注册申请已被驳回，请联系管理员"}

    if not verify_password(user, password):
        _mark_fail(user_id)
        left = MAX_FAILS - (_fails.get(user_id, (0, _now()))[0])
        store.log_login_event(user_id, 0, "密码错误", client_ip)
        tip = f"账号或密码不正确（再错 {left} 次将锁定 {LOCK_MINUTES} 分钟）" if left > 0 else "账号或密码不正确"
        return {"ok": False, "error": tip}

    _fails.pop(user_id, None)
    token = create_session(user_id, client_ip, user_agent)
    store.touch_login(user_id)
    store.log_login_event(user_id, 1, "", client_ip)
    return {"ok": True, "token": token, "user": public_user(store.get_user(user_id))}


# ======================================================================
# 四、权限（能力差别只写在这一处）
# ======================================================================
# 页面级：谁能打开哪些页；接口级：谁能调哪些接口。
# 前端隐藏按钮只是界面礼貌，真正的拦截在服务端，否则改前端就能越权。
PAGES_ROLE_ONLY = {
    "/ops.html": ("管理员",),
    # 办事类页面面向学生与教师；维修工只在工单/知识库之间工作
    "/chat.html": ("学生", "教师", "管理员"),
    "/repair.html": ("学生", "教师", "管理员"),
    "/decide.html": ("学生", "教师", "管理员"),
}


def can(user: dict, what: str) -> bool:
    """
    能力判断：can(user, "ticket.advance" | "ticket.view_all" | "ops.view" ...)。

    能力清单：
      chat.use / kb.view / decision.use / repair.submit / ticket.view
      ticket.view_all   看全校工单（教师、维修工、管理员）
      ticket.advance    任意合法状态流转（管理员）
      ticket.complete   把"派单中"完成为"已完工"（维修工）
      ops.view          运行观测与审计（管理员）
    """
    role = (user or {}).get("role", "")
    if role == "管理员":
        return True
    if role == "维修工":
        return what in {"kb.view", "ticket.view", "ticket.view_all", "ticket.complete"}
    if role == "教师":
        return what in {"chat.use", "kb.view", "decision.use", "repair.submit",
                        "ticket.view", "ticket.view_all"}
    # 学生
    return what in {"ticket.view", "chat.use", "kb.view", "decision.use", "repair.submit"}


def page_forbidden(user: dict, path: str) -> bool:
    """这个角色能不能打开这一页（不能看 → 服务端直接跳走，而不是"打开后报错"）。"""
    allowed = PAGES_ROLE_ONLY.get(path)
    return bool(allowed) and (user or {}).get("role") not in allowed
