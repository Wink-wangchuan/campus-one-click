"""自愿反馈与试用统计。统计单位分别为回答和去重账号，不从点击推断办结。"""
import hashlib
import hmac
import json
import math
import os
import statistics
from collections import defaultdict
from datetime import datetime, timedelta

from backend import db, store

_DEMO = {"student", "counselor01", "staff01", "admin", "internal-service"}
_KEY = os.urandom(32)


def cohort(user):
    uid = user["user_id"]
    if uid.lower() in _DEMO or uid.lower().startswith(("demo", "test", "qa-")):
        return "demo"
    invited = {x.strip() for x in os.getenv("CAMPUS_PILOT_USERS", "").split(",") if x.strip()}
    if uid in invited and user["role"] in ("学生", "教师", "辅导员", "维修工", "办事员"):
        return "pilot"
    return "other"


def receipt(user, trace_id):
    # 绑定当前回答和提问人，凭据只返回给当前客户端，服务重启后旧页面需重新提问。
    raw = json.dumps([user["user_id"], trace_id]).encode()
    return hmac.new(_KEY, raw, hashlib.sha256).hexdigest()


def _participant(uid):
    # 仅正式试用的自愿评价需要跨回答去重。普通反馈及演示不留账号标识。
    db.execute("INSERT OR IGNORE INTO meta(k,v,updated_at) VALUES('pilot_salt',?,?)",
               (os.urandom(32).hex(), store.now()))
    salt = bytes.fromhex(store.get_meta("pilot_salt"))
    return hmac.new(salt, uid.encode(), hashlib.sha256).hexdigest()


def record(user, trace_id, proof, outcome):
    if not proof.isascii() or not hmac.compare_digest(receipt(user, trace_id), proof):
        raise PermissionError
    group = cohort(user)
    with db.tx(immediate=True) as conn:
        row = conn.execute("SELECT 1 FROM traces WHERE trace_id=?", (trace_id,)).fetchone()
        if not row:
            raise PermissionError
        if outcome == "withdraw":
            conn.execute("DELETE FROM answer_feedback WHERE trace_id=?", (trace_id,))
        else:
            participant = _participant(user["user_id"]) if group == "pilot" else None
            conn.execute(
                "INSERT INTO answer_feedback(trace_id,cohort,participant,role,outcome,created_at) "
                "VALUES(?,?,?,?,?,?) ON CONFLICT(trace_id) DO UPDATE SET outcome=excluded.outcome",
                (trace_id, group, participant, user["role"], outcome, store.now()))
    return {"outcome": outcome, "cohort": group}


def summary():
    since = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
    feedback = db.query(
        "SELECT cohort, COUNT(*) AS responses, COUNT(DISTINCT participant) AS participants, "
        "SUM(outcome='resolved') AS resolved, "
        "COUNT(DISTINCT CASE WHEN role='学生' THEN participant END) AS students, "
        "COUNT(DISTINCT CASE WHEN role!='学生' THEN participant END) AS staff "
        "FROM answer_feedback WHERE created_at>=? GROUP BY cohort", (since,))
    by_group = {r.pop("cohort"): r for r in feedback}
    # 仅看业务入口记录的问答。按来源拆分，不用指南速度代替云端推理速度。
    times = defaultdict(list)
    for row in db.query("SELECT branch, total_ms, spans_json FROM traces "
                        "WHERE created_at>=? AND branch IN ('faq','knowledge') AND total_ms>=0",
                        (since,)):
        if row["branch"] == "faq":
            times["faq"].append(row["total_ms"])
        else:
            attrs = next((s.get("attrs", {}) for s in json.loads(row["spans_json"] or "[]")
                          if s.get("name") == "大模型节点"), {})
            if attrs.get("provider") == "agentarts" and not attrs.get("degraded"):
                times["agentarts"].append(row["total_ms"])
                if attrs.get("first_ms") is not None:
                    times["first"].append(attrs["first_ms"])
    latency = {}
    for provider, values in times.items():
        values.sort()
        latency[provider] = {"n": len(values), "median_ms": round(statistics.median(values), 1),
                             "p95_ms": round(values[math.ceil(.95 * len(values)) - 1], 1)}
    return {"days": 30, "groups": by_group, "latency": latency,
            "enrollment_configured": bool(os.getenv("CAMPUS_PILOT_USERS", "").strip())}
