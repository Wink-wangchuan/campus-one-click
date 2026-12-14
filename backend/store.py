# -*- coding: utf-8 -*-
"""
store.py —— 数据访问层（"真实数据"都从这一层进出）
================================================================
【这个文件干什么】
  tickets / traces / decisions / policies / kb 这些业务数据的读写全部收在这里。
  上层（HTTP 接口、插件、观测器）只调用这里的函数，不写 SQL。
  这样做的好处：数据库换实现（SQLite → 华为云 RDS）时，只改这一个文件。

【几处刻意的设计，答辩可以讲】
  1) 工单编号在事务里生成：BX20260923-0001 这种编号如果先查再写，
     两个人同时报修就会撞号；这里用 BEGIN IMMEDIATE 把"查+写"锁在一起。
  2) 知识库检索不重复造轮子：片段从数据库读出来，装载成项目原有的
     KnowledgeBase（BM25 索引），命中判定标准跟演示版完全一致——
     "换了存储，检索口径不变"，这才叫升级而不是重写。
  3) 决策记录只留痕不存隐私：画像里的数值字段掩码后入库，
     原文不落库（对应观测层的脱敏设计，是同一套合规逻辑的两个面）。
================================================================
"""

import hashlib
import json
from datetime import datetime

from config import TOP_K, HIT_THRESHOLD
from knowledge_base import Chunk, KnowledgeBase
from backend import db


def now() -> str:
    """统一时间格式（数据库里存字符串，人类可读、排序即时间序）。"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ======================================================================
# 一、知识库
# ======================================================================
def replace_kb(docs: list, chunks: list) -> dict:
    """
    用最新解析结果**整体替换**知识库（先清空再写入，保证与文件一致）。
    参数：
      docs   —— [{doc_id,title,category,file_path,sha256,chunk_count}]
      chunks —— [Chunk 对象]（直接复用 knowledge_base 切分的结果，口径统一）
    """
    with db.tx() as conn:
        conn.execute("DELETE FROM kb_chunks")
        conn.execute("DELETE FROM kb_docs")
        ts = now()
        conn.executemany(
            "INSERT INTO kb_docs(doc_id,title,category,file_path,sha256,chunk_count,imported_at)"
            " VALUES(?,?,?,?,?,?,?)",
            [(d["doc_id"], d["title"], d["category"], d.get("file_path", ""),
              d.get("sha256", ""), d.get("chunk_count", 0), ts) for d in docs])
        conn.executemany(
            "INSERT INTO kb_chunks(chunk_id,doc_id,seq,section,text,char_len)"
            " VALUES(?,?,?,?,?,?)",
            [(c.chunk_id, c.doc_id, i, c.section, c.text, len(c.text))
             for i, c in enumerate(chunks, start=1)])
    return {"文档数": len(docs), "片段数": len(chunks)}


def list_docs() -> list:
    """知识库文档清单（带片段数）。"""
    return db.query("SELECT doc_id,title,category,chunk_count,imported_at FROM kb_docs"
                    " ORDER BY doc_id")


def kb_overview() -> dict:
    """知识库概览：文档数/片段数/分类分布/平均长度——状态页和答辩材料都用它。"""
    row = db.query_one("SELECT COUNT(*) AS chunks, AVG(char_len) AS avg_len FROM kb_chunks") or {}
    cats = db.query("SELECT d.category AS c, COUNT(*) AS n FROM kb_chunks k"
                    " JOIN kb_docs d ON d.doc_id=k.doc_id GROUP BY d.category ORDER BY n DESC")
    return {
        "文档数": (db.query_one("SELECT COUNT(*) AS n FROM kb_docs") or {}).get("n", 0),
        "片段数": row.get("chunks", 0),
        "平均片段长度": round(row.get("avg_len") or 0, 1),
        "分类分布": {r["c"]: r["n"] for r in cats},
    }


# 索引缓存：知识库不长变（只有导入时会变），所以构建一次就复用。
# 用"片段数 + 最后导入时间"当缓存键——导入过就自动失效。
_kb_cache = {"key": None, "kb": None}


def get_db_kb() -> KnowledgeBase:
    """把数据库里的片段装载成 BM25 可检索的 KnowledgeBase（带缓存）。"""
    rows = db.query("SELECT k.chunk_id,k.doc_id,d.title,d.category,k.section,k.text"
                    " FROM kb_chunks k JOIN kb_docs d ON d.doc_id=k.doc_id ORDER BY k.seq")
    key = tuple((r["chunk_id"], r["title"], r["category"], r["section"], r["text"]) for r in rows)
    if _kb_cache["key"] == key and _kb_cache["kb"] is not None:
        return _kb_cache["kb"]
    kb = KnowledgeBase()
    kb.chunks = [Chunk(chunk_id=r["chunk_id"], doc_id=r["doc_id"], title=r["title"],
                       category=r["category"], section=r["section"], text=r["text"])
                 for r in rows]
    kb._build_index()
    _kb_cache.update(key=key, kb=kb)
    return kb


def search(query: str, category: str = None, top_k: int = None) -> dict:
    """
    知识库检索（接口 /api/kb/search 用它）。
    返回：{hit, score, chunks:[{chunk_id,doc_id,title,category,section,text,score}]}
    """
    kb = get_db_kb()
    res = kb.hit_test(query, category=category) if not top_k else {
        "chunks": kb.search(query, top_k, category=category)}
    chunks = res["chunks"]
    score = chunks[0].score if chunks else 0.0
    return {
        "hit": score >= HIT_THRESHOLD,
        "score": score,
        "threshold": HIT_THRESHOLD,
        "chunks": [{"chunk_id": c.chunk_id, "doc_id": c.doc_id, "title": c.title,
                    "category": c.category, "section": c.section,
                    "text": c.text, "score": c.score} for c in chunks[:top_k or TOP_K]],
    }


# ======================================================================
# 二、政策规则库
# ======================================================================
def replace_policies(policies: list) -> int:
    """整体替换政策库。字段映射：JSON 里的数组/对象统一转成 JSON 字符串存。"""
    ts = now()
    with db.tx() as conn:
        conn.execute("DELETE FROM policies")
        conn.executemany(
            "INSERT INTO policies(policy_id,name,category,amount,conditions_json,materials_json,"
            "deadline,deadline_month,source,exclusive_json,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            [(p["id"], p["name"], p.get("category", ""), p.get("amount", ""),
              json.dumps(p.get("conditions", []), ensure_ascii=False),
              json.dumps(p.get("materials", []), ensure_ascii=False),
              p.get("deadline", ""), p.get("deadline_month", 12), p.get("source", ""),
              json.dumps(p.get("exclusive_with", []), ensure_ascii=False), ts)
             for p in policies])
    return len(policies)


def list_policies() -> list:
    """政策清单（接口展示用，JSON 字段已展开成对象，前端可直接渲染）。"""
    rows = db.query("SELECT * FROM policies ORDER BY policy_id")
    for r in rows:
        r["conditions"] = json.loads(r.pop("conditions_json") or "[]")
        r["materials"] = json.loads(r.pop("materials_json") or "[]")
        r["exclusive_with"] = json.loads(r.pop("exclusive_json") or "[]")
    return rows


def load_policies_dict() -> dict:
    """
    按 policy_rules.py 期望的结构返回政策（{"policies":[...]}）。
    这样规则引擎不用改一行代码，就能从数据库读规则——"存储可换、规则不变"。
    """
    rows = db.query("SELECT * FROM policies ORDER BY policy_id")
    if not rows:
        return {}
    pols = []
    for r in rows:
        pols.append({
            "id": r["policy_id"], "name": r["name"], "category": r["category"],
            "amount": r["amount"],
            "conditions": json.loads(r["conditions_json"] or "[]"),
            "materials": json.loads(r["materials_json"] or "[]"),
            "deadline": r["deadline"], "deadline_month": r["deadline_month"],
            "source": r["source"],
            "exclusive_with": json.loads(r["exclusive_json"] or "[]"),
        })
    # field_labels（字段名→中文名）跟着政策数据一起入库（meta 表），
    # 这样换台机器跑也不会出现"判定对了、中文名对不上"的问题。
    labels = {}
    raw_labels = get_meta("field_labels")
    if raw_labels:
        try:
            labels = json.loads(raw_labels)
        except ValueError:
            labels = {}
    return {"policies": pols, "field_labels": labels or FALLBACK_FIELD_LABELS}


# ======================================================================
# 三、报修工单（含状态流转）
# ======================================================================
def _next_ticket_id(conn) -> str:
    """
    生成当天的下一个工单号：BX20260923-0001。
    为什么要放在事务里（BEGIN IMMEDIATE）：编号靠"数当天已有多少单"得来，
    如果两个人同时报修，各自数到同一个数就会撞号。
    加锁后第二个人会等第一个人提交完再数，编号顺序就不会重复。
    """
    day = datetime.now().strftime("%Y%m%d")
    prefix = f"BX{day}-"
    row = conn.execute("SELECT MAX(CAST(SUBSTR(ticket_id, ?) AS INTEGER)) AS n "
                       "FROM tickets WHERE ticket_id LIKE ?",
                       (len(prefix) + 1, prefix + "%")).fetchone()
    return f"{prefix}{((row['n'] or 0) + 1):04d}"


def create_ticket(location: str, category: str, description: str, contact: str = "",
                  urgency: str = "一般", source: str = "text", image_path: str = "",
                  vision: dict = None, owner_id: str = None, request_id: str = None) -> dict:
    """
    建单：写 tickets + 写一条 ticket_events（状态流转的第一条）。
    返回完整工单记录（包含工单号、状态、时间）。
    """
    with db.tx(immediate=True) as conn:
        if owner_id and request_id:
            existing = conn.execute(
                "SELECT ticket_id FROM tickets WHERE owner_id=? AND request_id=?",
                (owner_id, request_id)).fetchone()
            if existing:
                return get_ticket(existing["ticket_id"])
        ticket_id = _next_ticket_id(conn)
        ts = now()
        conn.execute(
            "INSERT INTO tickets(ticket_id,location,category,description,urgency,status,contact,"
            "source,image_path,vision_json,created_at,updated_at,owner_id,request_id)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (ticket_id, location, category, description, urgency, "已受理", contact, source,
             image_path, json.dumps(vision or {}, ensure_ascii=False), ts, ts, owner_id, request_id))
        conn.execute("INSERT INTO ticket_events(ticket_id,old_status,new_status,note,created_at)"
                     " VALUES(?,?,?,?,?)", (ticket_id, "", "已受理", "工单创建", ts))
    return get_ticket(ticket_id)


def get_ticket(ticket_id: str, owner_id: str = None):
    """按工单号查单（含状态流转历史）。"""
    sql, args = "SELECT * FROM tickets WHERE ticket_id=?", (ticket_id,)
    if owner_id is not None:
        sql += " AND owner_id=?"
        args += (owner_id,)
    row = db.query_one(sql, args)
    if not row:
        return None
    row.pop("request_id")
    row["vision"] = json.loads(row.pop("vision_json") or "{}")
    row["events"] = db.query(
        "SELECT old_status,new_status,note,created_at FROM ticket_events"
        " WHERE ticket_id=? ORDER BY id", (ticket_id,))
    return row


def list_tickets(status: str = None, limit: int = 50, category: str = None,
                 owner_id: str = None, source: str = None) -> list:
    """工单列表（可按状态/类型过滤）——真实后端才有的"查得到、筛得出"。"""
    sql, args = "SELECT * FROM tickets WHERE 1=1", []
    for column, value in (("status", status), ("category", category),
                          ("owner_id", owner_id), ("source", source)):
        if value is not None:
            sql += f" AND {column}=?"
            args.append(value)
    sql += " ORDER BY created_at DESC, ticket_id DESC LIMIT ?"
    args.append(int(limit))
    rows = db.query(sql, tuple(args))
    for r in rows:
        r.pop("request_id")
        r["vision"] = json.loads(r.pop("vision_json") or "{}")
    return rows


def ticket_stats(owner_id: str = None) -> dict:
    """工单统计：按状态、按类型、今日新增、满意度、平均处理时长。"""
    scope = " AND owner_id=?" if owner_id is not None else ""
    args = (owner_id,) if owner_id is not None else ()
    by_status = {r["status"]: r["n"] for r in db.query(
        "SELECT status,COUNT(*) AS n FROM tickets WHERE 1=1" + scope + " GROUP BY status", args)}
    by_cat = {r["category"]: r["n"] for r in db.query(
        "SELECT category,COUNT(*) AS n FROM tickets WHERE 1=1" + scope
        + " GROUP BY category ORDER BY n DESC", args)}
    today = datetime.now().strftime("%Y-%m-%d")
    totals = db.query_one("SELECT COUNT(*) AS total, COUNT(CASE WHEN created_at LIKE ? THEN 1 END) AS today,"
                          " COUNT(CASE WHEN source='photo' THEN 1 END) AS photos FROM tickets"
                          " WHERE 1=1" + scope, (today + "%", *args))
    # 满意度：只统计已评价的工单，未评价的不拉低均值
    rated = db.query_one("SELECT COUNT(rating) AS n, AVG(rating) AS avg FROM tickets"
                         " WHERE rating IS NOT NULL" + scope, args)
    # 平均处理时长：从建单到"已完工"那条流转记录，按分钟
    handled = db.query_one(
        "SELECT AVG((julianday(e.created_at) - julianday(t.created_at)) * 1440.0) AS m,"
        " COUNT(*) AS n FROM tickets t JOIN ticket_events e ON e.ticket_id = t.ticket_id"
        " AND e.new_status = '已完工' AND e.id = (SELECT MIN(id) FROM ticket_events"
        " WHERE ticket_id = t.ticket_id AND new_status = '已完工')"
        " WHERE t.status = '已完工'" + scope.replace("owner_id", "t.owner_id"), args)
    avg_min = handled.get("m")
    return {"总数": totals["total"], "今日新增": totals["today"], "按状态": by_status, "按类型": by_cat,
            "拍照报修数": totals["photos"],
            "已评价数": rated["n"] or 0,
            "满意度": round(rated["avg"], 2) if rated["avg"] is not None else None,
            "平均处理时长分钟": round(avg_min, 1) if avg_min is not None else None,
            "已完工单数": handled.get("n") or 0}


def rate_ticket(ticket_id: str, score: int, note: str = "", owner_id: str = None) -> dict:
    """
    完工评价：只有已完工的工单能评，且只评一次。
    评分写回 tickets，同时在 ticket_events 留一条痕迹，答辩时能说明"数据是闭环的"。
    """
    ticket_id = (ticket_id or "").strip().upper()
    if not 1 <= int(score) <= 5:
        return {"ok": False, "error": "评分需在 1 到 5 之间", "http_status": 400}
    with db.tx(immediate=True) as conn:
        sql, args = "SELECT status,rating FROM tickets WHERE ticket_id=?", [ticket_id]
        if owner_id is not None:
            sql += " AND owner_id=?"
            args.append(owner_id)
        cur = conn.execute(sql, tuple(args)).fetchone()
        if not cur:
            return {"ok": False, "error": f"工单 {ticket_id} 不存在", "http_status": 404}
        if cur["status"] != "已完工":
            return {"ok": False, "error": "工单完工后才能评价", "http_status": 409}
        if cur["rating"] is not None:
            return {"ok": False, "error": "该工单已评价过", "http_status": 409}
        ts = now()
        conn.execute("UPDATE tickets SET rating=?,rating_note=?,rated_at=?,updated_at=?"
                     " WHERE ticket_id=?", (int(score), note or "", ts, ts, ticket_id))
        conn.execute("INSERT INTO ticket_events(ticket_id,old_status,new_status,note,created_at)"
                     " VALUES(?,?,?,?,?)", (ticket_id, "已完工", "已完工",
                                            f"学生评价 {int(score)} 星" + (f"：{note}" if note else ""), ts))
    return {"ok": True, "ticket_id": ticket_id, "rating": int(score), "rated_at": ts}


TICKET_TRANSITIONS = {
    "已受理": ("派单中", "已取消"),
    "派单中": ("已完工", "已取消"),
    "已完工": (),
    "已取消": (),
}


def update_ticket_status(ticket_id: str, new_status: str, note: str = "") -> dict:
    """
    工单状态流转（已受理 → 派单中 → 已完工 / 已取消）。
    真实系统里这一步由后勤师傅在手持端点击完成；这里开放成接口，
    是为了让演示能走完整生命周期，也为了证明"后端能改数据，不只是能读"。
    """
    with db.tx(immediate=True) as conn:
        cur = conn.execute("SELECT status FROM tickets WHERE ticket_id=?", (ticket_id,)).fetchone()
        if not cur:
            return {"ok": False, "error": f"工单 {ticket_id} 不存在", "http_status": 404}
        old = cur["status"]
        if new_status == old:
            return {"ok": True, "ticket_id": ticket_id, "old_status": old, "new_status": new_status}
        if new_status not in TICKET_TRANSITIONS.get(old, ()):
            return {"ok": False, "error": f"工单无法从「{old}」更新为「{new_status}」", "http_status": 409}
        ts = now()
        conn.execute("UPDATE tickets SET status=?, updated_at=? WHERE ticket_id=?",
                     (new_status, ts, ticket_id))
        conn.execute("INSERT INTO ticket_events(ticket_id,old_status,new_status,note,created_at)"
                     " VALUES(?,?,?,?,?)", (ticket_id, old, new_status, note or "手工更新", ts))
    return {"ok": True, "ticket_id": ticket_id, "old_status": old, "new_status": new_status}


# ======================================================================
# 四、观测（Trace / Metric）
# ======================================================================
def save_trace(t: dict) -> None:
    """把一次问答的观测数据写库（表结构与 observability.Tracer.to_dict() 对齐）。"""
    db.execute(
        "INSERT OR REPLACE INTO traces(trace_id,time,question,question_masked,agent,branch,hit,"
        "tools_json,total_ms,prompt_tokens,completion_tokens,cost_cny,error,spans_json,created_at)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (t.get("trace_id"), t.get("time") or now(), t.get("question", ""),
         1 if t.get("question_masked") else 0, t.get("agent", ""), t.get("branch", ""),
         1 if t.get("hit") else 0, json.dumps(t.get("tools") or [], ensure_ascii=False),
         float(t.get("total_ms") or 0), int(t.get("prompt_tokens") or 0),
         int(t.get("completion_tokens") or 0), float(t.get("cost_cny") or 0),
         t.get("error") or "", json.dumps(t.get("spans") or [], ensure_ascii=False), now()))


def list_traces(limit: int = 50) -> list:
    """最近的调用链（网页观测面板用）。"""
    rows = db.query("SELECT * FROM traces ORDER BY created_at DESC, trace_id DESC LIMIT ?",
                    (int(limit),))
    for r in rows:
        r["tools"] = json.loads(r.pop("tools_json") or "[]")
        # 只返回路由摘要。旧记录没有 provider 时保留未知状态。
        spans = json.loads(r.pop("spans_json") or "[]")
        attrs = next((s.get("attrs") or {} for s in spans if s.get("name") in ("大模型节点", "指南直答", "资助标准核对")), {})
        r["nodes"] = [{"name": s.get("name"), "ms": s.get("ms", 0)} for s in spans
                      if s.get("name") and s["name"] != "子智能体处理"]
        r["first_ms"] = attrs.get("first_ms")
        r["provider"] = attrs.get("provider", "" if attrs else "local")
        r["workflow"] = attrs.get("workflow", "")
        r["degraded"] = bool(attrs.get("degraded"))
    return rows


def metrics() -> dict:
    """
    指标汇总：从 traces 表算（不是从内存算）——服务重启后指标不丢，这是"真实后端"的意义。
    """
    total = (db.query_one("SELECT COUNT(*) AS n FROM traces") or {}).get("n", 0)
    if not total:
        return {"请求数": 0, "平均时延(ms)": 0, "P95时延(ms)": 0, "失败数": 0,
                "工具调用次数": 0, "估算总成本(元)": 0, "各智能体处理量": {}, "知识库分支命中率": "-"}
    lat = [r["total_ms"] for r in db.query("SELECT total_ms FROM traces ORDER BY total_ms")]
    p95 = lat[min(len(lat) - 1, int(len(lat) * 0.95))]
    err = (db.query_one("SELECT COUNT(*) AS n FROM traces WHERE error!=''") or {}).get("n", 0)
    cost = (db.query_one("SELECT SUM(cost_cny) AS s FROM traces") or {}).get("s") or 0
    kb_rows = db.query("SELECT hit FROM traces WHERE branch='knowledge'")
    hit_rate = (f"{sum(1 for r in kb_rows if r['hit'])}/{len(kb_rows)} = "
                f"{(100.0 * sum(1 for r in kb_rows if r['hit']) / len(kb_rows)):.1f}%"
                if kb_rows else "-")
    tools = 0
    for r in db.query("SELECT tools_json FROM traces"):
        tools += len(json.loads(r["tools_json"] or "[]"))
    agents = {r["agent"]: r["n"] for r in db.query(
        "SELECT agent,COUNT(*) AS n FROM traces GROUP BY agent ORDER BY n DESC")}
    return {
        "请求数": total,
        "平均时延(ms)": round(sum(lat) / len(lat), 2),
        "P95时延(ms)": round(p95, 2),
        "失败数": err,
        "工具调用次数": tools,
        "估算总成本(元)": round(cost, 6),
        "知识库分支命中率": hit_rate,
        "各智能体处理量": agents,
        "数据来源": "SQLite traces 表",
    }


# ======================================================================
# 五、决策记录（合规留痕）
# ======================================================================
def _mask_value(v):
    """数值掩码：18 → 1*，82 → 8*；布尔/文字照原样（它们本身不是身份信息）。"""
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        s = str(v)
        return s[0] + "*" * (len(s) - 1) if len(s) > 1 else "*"
    return v


def save_decision(profile: dict, result: dict, answer_len: int) -> int:
    """
    决策留痕：只存"填了哪些字段 + 掩码后的画像 + 判定结果"，不存问题原文。
    为什么：画像里有排名、分数这类个人信息，判定过程需要可复盘，
    但没有必要把原始数值长期留在库里——最小必要原则。
    """
    masked = {k: "*" for k in (profile or {})}
    cur = db.execute(
        "INSERT INTO decisions(created_at,profile_keys,profile_masked,eligible_json,blocked_json,"
        "need_info_json,conflicts_json,sources_json,answer_len) VALUES(?,?,?,?,?,?,?,?,?)",
        (now(),
         json.dumps(sorted((profile or {}).keys()), ensure_ascii=False),
         json.dumps(masked, ensure_ascii=False),
         json.dumps([i["policy"]["name"] for i in result.get("eligible", [])], ensure_ascii=False),
         json.dumps([i["policy"]["name"] for i in result.get("blocked", [])], ensure_ascii=False),
         json.dumps([i["policy"]["name"] for i in result.get("need_info", [])], ensure_ascii=False),
         json.dumps([f"{c['a']} 与 {c['b']} 不可同时获得" for c in result.get("conflicts", [])],
                    ensure_ascii=False),
         json.dumps(sorted({i["policy"].get("source", "") for status in ("eligible", "blocked", "need_info")
                              for i in result.get(status, [])}),
                    ensure_ascii=False),
         int(answer_len)))
    return cur.lastrowid


def list_decisions(limit: int = 20) -> list:
    """决策记录列表（状态页展示"决策可溯源、画像不落库"的实证）。"""
    rows = db.query("SELECT * FROM decisions ORDER BY id DESC LIMIT ?", (int(limit),))
    for r in rows:
        for k in ("profile_masked", "eligible_json", "blocked_json", "need_info_json",
                  "conflicts_json", "sources_json", "profile_keys"):
            r[k.replace("_json", "")] = json.loads(r.pop(k) or "[]") if k != "profile_masked" \
                else json.loads(r.pop(k) or "{}")
    return rows


# ======================================================================
# 六、评测集与评估结果
# ======================================================================
def replace_eval_cases(cases: list) -> int:
    """把评测集导入库（服务端跑评估时从库读，保证"用哪版用例评的"可追溯）。"""
    ts = now()
    with db.tx() as conn:
        conn.execute("DELETE FROM eval_cases")
        conn.executemany("INSERT INTO eval_cases(case_id,category,question,payload_json,imported_at)"
                         " VALUES(?,?,?,?,?)",
                         [(c["id"], c.get("category", ""), c["question"],
                           json.dumps(c, ensure_ascii=False), ts) for c in cases])
    return len(cases)


def save_eval_run(report: dict) -> int:
    """保存一次评估结果（总通过率、按类别、按评估器、明细）。"""
    cur = db.execute(
        "INSERT INTO eval_runs(started_at,total_cases,passed_cases,pass_rate,by_category_json,"
        "by_evaluator_json,detail_json) VALUES(?,?,?,?,?,?,?)",
        (report.get("运行时间") or now(), report.get("用例数", 0), report.get("通过数", 0),
         report.get("总体通过率", 0.0),
         json.dumps(report.get("按类别通过率", {}), ensure_ascii=False),
         json.dumps(report.get("评估器通过率", {}), ensure_ascii=False),
         json.dumps(report.get("明细", []), ensure_ascii=False)))
    return cur.lastrowid


def list_eval_runs(limit: int = 10) -> list:
    """历史评估记录（可对比"这次改完是不是变差了"）。"""
    rows = db.query("SELECT run_id,started_at,total_cases,passed_cases,pass_rate,"
                    "by_category_json,by_evaluator_json FROM eval_runs"
                    " ORDER BY run_id DESC LIMIT ?", (int(limit),))
    for r in rows:
        r["by_category"] = json.loads(r.pop("by_category_json") or "{}")
        r["by_evaluator"] = json.loads(r.pop("by_evaluator_json") or "{}")
    return rows


# ======================================================================
# 七、上传照片（对象存储元数据）
# ======================================================================
def record_upload(filename: str, stored_path: str, size: int, sha256: str = "",
                  owner_id: str = None, vision: dict = None) -> int:
    """记录一次照片上传（文件落盘 + 元数据入库，对应 OBS 的"对象 + 对象元数据"）。"""
    cur = db.execute("INSERT INTO uploads(filename,stored_path,bytes,sha256,uploaded_at,owner_id,vision_json)"
                     " VALUES(?,?,?,?,?,?,?)", (filename, stored_path, int(size), sha256, now(),
                                               owner_id, json.dumps(vision, ensure_ascii=False)))
    return cur.lastrowid


def list_uploads(limit: int = 20) -> list:
    return db.query("SELECT id, filename, stored_path, bytes, sha256, uploaded_at "
                    "FROM uploads ORDER BY id DESC LIMIT ?", (int(limit),))


def get_upload(upload_id: int = None, stored_path: str = "", owner_id: str = None):
    if upload_id is not None:
        sql, args = "SELECT * FROM uploads WHERE id=?", (upload_id,)
    else:
        sql, args = "SELECT * FROM uploads WHERE stored_path=?", (stored_path,)
    if owner_id is not None:
        sql += " AND owner_id=?"
        args += (owner_id,)
    upload = db.query_one(sql + " ORDER BY id DESC LIMIT 1", args)
    if upload:
        upload["vision"] = json.loads(upload.pop("vision_json") or "null")
    return upload


def sha256_file(path: str) -> str:
    """算文件指纹（判断图片是否重复上传、知识库文件是否变更时都用它）。"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 16), b""):
            h.update(blk)
    return h.hexdigest()


# ======================================================================
# 八、元数据（键值对）
# ======================================================================
# 兜底用的字段中文名（当库里还没导入 field_labels 时用它，保证接口不会返回空）
FALLBACK_FIELD_LABELS = {
    "comprehensive_rank_pct": "综合考评排名（前百分之几）",
    "grade": "年级", "gpa": "平均学分绩点", "gpa_rank_pct": "成绩排名（百分位，越小越好）",
    "avg_score": "学年平均成绩", "discipline": "违纪记录",
    "poverty_certified": "家庭经济困难认定", "failed_courses": "不及格课程门数",
    "credits_ok": "学分是否修满", "defense_ok": "毕业设计（论文）答辩是否通过",
    "transfer_quota": "转入专业是否有接收名额",
}


def set_meta(k: str, v: str) -> None:
    db.execute("INSERT INTO meta(k,v,updated_at) VALUES(?,?,?)"
               " ON CONFLICT(k) DO UPDATE SET v=excluded.v, updated_at=excluded.updated_at",
               (k, v, now()))


def get_meta(k: str) -> str:
    row = db.query_one("SELECT v FROM meta WHERE k=?", (k,))
    return row["v"] if row else ""


# ======================================================================
# 九、账号与会话（登录用）
# ======================================================================
# 说明：这一节只做"取数/存数"，密码怎么算、会话怎么发在 auth.py 里。
# SQL 全部留在这一层，是为了以后换数据库（比如华为云 RDS）时只改这一个文件。
def get_user(user_id: str):
    """按账号取用户（含密码材料，只给 auth.py 用，别往外发）。"""
    return db.query_one("SELECT * FROM users WHERE user_id=?", ((user_id or "").strip(),))


def list_users(include_disabled: bool = True, status: str = None) -> list:
    """账号清单（不含密码材料，界面与命令行都能用）。"""
    sql = "SELECT user_id,name,role,dept,disabled,status,created_at,last_login_at FROM users"
    where, args = [], []
    if not include_disabled:
        where.append("disabled=0")
    if status:
        where.append("status=?")
        args.append(status)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY role DESC, user_id"
    return db.query(sql, tuple(args))


def upsert_user(user_id: str, name: str, role: str, dept: str,
                pw_salt: str, pw_hash: str, iterations: int, status: str = "active") -> None:
    """新增或更新账号（存在就改资料与密码，不存在就建）。"""
    db.execute(
        "INSERT INTO users(user_id,name,role,dept,pw_salt,pw_hash,iterations,disabled,status,created_at)"
        " VALUES(?,?,?,?,?,?,?,0,?,?)"
        " ON CONFLICT(user_id) DO UPDATE SET name=excluded.name, role=excluded.role,"
        " dept=excluded.dept, pw_salt=excluded.pw_salt, pw_hash=excluded.pw_hash,"
        " iterations=excluded.iterations, disabled=0, status=excluded.status",
        (user_id.strip(), name, role, dept, pw_salt, pw_hash, iterations, status, now()))


def create_pending_user(user_id: str, name: str, dept: str,
                        pw_salt: str, pw_hash: str, iterations: int) -> None:
    """注册申请：先落一条 status=pending 的账号，管理员审批通过后才可登录。"""
    db.execute(
        "INSERT INTO users(user_id,name,role,dept,pw_salt,pw_hash,iterations,disabled,status,created_at)"
        " VALUES(?,?,?,?,?,?,?,0,'pending',?)",
        (user_id.strip(), name, "学生", dept, pw_salt, pw_hash, iterations, now()))


def set_user_status(user_id: str, status: str) -> int:
    return db.execute("UPDATE users SET status=? WHERE user_id=?", (status, user_id)).rowcount


def set_user_role(user_id: str, role: str) -> int:
    return db.execute("UPDATE users SET role=? WHERE user_id=?", (role, user_id)).rowcount


def update_user_password(user_id: str, pw_salt: str, pw_hash: str, iterations: int) -> int:
    return db.execute(
        "UPDATE users SET pw_salt=?, pw_hash=?, iterations=? WHERE user_id=?",
        (pw_salt, pw_hash, iterations, user_id)).rowcount


def create_account_request(user_id: str, kind: str, note: str = "") -> int:
    cur = db.execute(
        "INSERT INTO account_requests(user_id,kind,note,status,created_at)"
        " VALUES(?,?,?,'pending',?)", (user_id, kind, note, now()))
    return cur.lastrowid


def has_pending_request(user_id: str, kind: str) -> bool:
    row = db.query_one(
        "SELECT id FROM account_requests WHERE user_id=? AND kind=? AND status='pending'"
        " ORDER BY id DESC LIMIT 1", (user_id, kind))
    return bool(row)


def list_account_requests(status: str = "pending", limit: int = 100) -> list:
    return db.query(
        "SELECT id,user_id,kind,note,status,created_at,handled_at,handled_by"
        " FROM account_requests WHERE status=? ORDER BY id DESC LIMIT ?", (status, int(limit)))


def get_account_request(req_id: int):
    return db.query_one("SELECT * FROM account_requests WHERE id=?", (int(req_id),))


def finish_account_request(req_id: int, status: str, handled_by: str) -> int:
    return db.execute(
        "UPDATE account_requests SET status=?, handled_at=?, handled_by=? WHERE id=?",
        (status, now(), handled_by, int(req_id))).rowcount


def set_user_disabled(user_id: str, disabled: bool) -> int:
    """停用/启用账号。停用后现有会话会在下一次请求时被清掉（见 auth.current_user）。"""
    cur = db.execute("UPDATE users SET disabled=? WHERE user_id=?",
                     (1 if disabled else 0, user_id))
    return cur.rowcount


def delete_user(user_id: str) -> int:
    """删除账号（连同它的会话一起清）。"""
    with db.tx() as conn:
        conn.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
        cur = conn.execute("DELETE FROM users WHERE user_id=?", (user_id,))
    return cur.rowcount


def touch_login(user_id: str) -> None:
    """记录最后登录时间。"""
    db.execute("UPDATE users SET last_login_at=? WHERE user_id=?", (now(), user_id))


# ---------- 会话 ----------
def create_session_row(token: str, user_id: str, client_ip: str, user_agent: str,
                       expires_at: str) -> None:
    db.execute("INSERT INTO sessions(token,user_id,client_ip,user_agent,created_at,expires_at)"
               " VALUES(?,?,?,?,?,?)", (token, user_id, client_ip, user_agent, now(), expires_at))


def get_session_row(token: str):
    """取会话（顺带判过期：过期就删掉并返回 None），带上账号与角色，方便一次查询拿全。"""
    row = db.query_one("SELECT * FROM sessions WHERE token=?", (token,))
    if not row:
        return None
    if row["expires_at"] <= now():
        db.execute("DELETE FROM sessions WHERE token=?", (token,))
        return None
    return row


def delete_session_row(token: str) -> None:
    db.execute("DELETE FROM sessions WHERE token=?", (token,))


def delete_user_sessions(user_id: str) -> int:
    """踢某人下线（改密码/停用时用）。"""
    return db.execute("DELETE FROM sessions WHERE user_id=?", (user_id,)).rowcount


def delete_expired_sessions() -> int:
    return db.execute("DELETE FROM sessions WHERE expires_at<=?", (now(),)).rowcount


def count_sessions() -> dict:
    """在线会话概览：总数 + 按人（管理员在观测页能一眼看到谁还挂着）。"""
    total = (db.query_one("SELECT COUNT(*) AS n FROM sessions WHERE expires_at>?",
                          (now(),)) or {}).get("n", 0)
    rows = db.query("SELECT user_id, COUNT(*) AS n, MAX(created_at) AS last_created"
                    " FROM sessions WHERE expires_at>? GROUP BY user_id ORDER BY n DESC", (now(),))
    return {"在线会话数": total, "按账号": rows}


# ---------- 登录审计 ----------
def log_login_event(user_id: str, ok: bool, reason: str, client_ip: str) -> int:
    cur = db.execute("INSERT INTO login_events(user_id,ok,reason,client_ip,created_at)"
                     " VALUES(?,?,?,?,?)",
                     (user_id or "-", 1 if ok else 0, reason or "", (client_ip or "")[:64], now()))
    return cur.lastrowid


def list_login_events(limit: int = 30) -> list:
    return db.query("SELECT * FROM login_events ORDER BY id DESC LIMIT ?", (int(limit),))
