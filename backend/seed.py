# -*- coding: utf-8 -*-
"""
seed.py —— 把项目里的**真实数据**导入数据库
================================================================
【导入哪些东西】
  1) 知识库：data/kb/*.md  →  kb_docs + kb_chunks
     直接复用项目原有的切分逻辑（knowledge_base.KnowledgeBase），
     保证"数据库里的分段"和"演示版检索到的分段"是同一份，不会出现两套口径。
  2) 政策规则库：data/policies.json  →  policies（含 field_labels 进 meta 表）
  3) 评测集：data/eval_cases.json    →  eval_cases
  4) 历史数据：data/tickets.jsonl、data/traces.jsonl  →  tickets / traces
     这一步是有意为之：以前用文件跑出来的工单和观测记录不该丢，
     迁到库里之后状态页上能直接看到历史，而不是"换后端就从零开始"。

【为什么要算文件指纹（sha256）】
  知识库是"文件 → 库"的单向同步。存下 sha256 之后，
  下次种子可以比对指纹跳过没变的文件；答辩时也能证明"库里的内容对应哪一版文件"。
================================================================
"""

import glob
import json
import os

from config import KB_DIR, DATA_DIR, EVAL_FILE, TICKET_FILE, TRACE_FILE
from knowledge_base import KnowledgeBase
from backend import db, store


# ----------------------------------------------------------------------
# 一、知识库
# ----------------------------------------------------------------------
def seed_kb() -> dict:
    """解析 data/kb/*.md，写入 kb_docs / kb_chunks（整体替换）。"""
    kb = KnowledgeBase().build(KB_DIR)          # 复用项目原有切分逻辑

    # 按文档分组，顺便把每篇文档的元信息凑齐
    by_doc = {}
    for c in kb.chunks:
        by_doc.setdefault(c.doc_id, []).append(c)

    # 文件名 → 路径（doc_id 是去掉扩展名的文件名）
    path_of = {os.path.splitext(os.path.basename(p))[0]: p
               for p in sorted(glob.glob(os.path.join(KB_DIR, "*.md")))}

    docs = []
    for doc_id, cs in by_doc.items():
        path = path_of.get(doc_id, "")
        docs.append({
            "doc_id": doc_id,
            "title": cs[0].title,
            "category": cs[0].category,
            "file_path": path,
            "sha256": store.sha256_file(path) if path and os.path.exists(path) else "",
            "chunk_count": len(cs),
        })
    result = store.replace_kb(docs, kb.chunks)
    return {"导入文档": result["文档数"], "导入片段": result["片段数"],
            "平均片段长度": round(kb.avg_len, 1)}


# ----------------------------------------------------------------------
# 二、政策规则库
# ----------------------------------------------------------------------
def seed_policies(path: str = None) -> dict:
    """把 data/policies.json 里的政策和字段名映射一起入库。"""
    path = path or os.path.join(DATA_DIR, "policies.json")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    n = store.replace_policies(data.get("policies", []))
    store.set_meta("field_labels", json.dumps(data.get("field_labels", {}), ensure_ascii=False))
    store.set_meta("policies_source", path)
    return {"导入政策": n, "字段中文名": len(data.get("field_labels", {}))}


# ----------------------------------------------------------------------
# 三、评测集
# ----------------------------------------------------------------------
def seed_eval_cases(path: str = None) -> dict:
    """把评测集导入库（评估时从库读，保证"用哪版用例评的"说得清）。"""
    path = path or EVAL_FILE
    if not os.path.exists(path):
        return {"导入评测用例": 0, "说明": "没有找到评测集文件"}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    cases = data.get("cases", data if isinstance(data, list) else [])
    return {"导入评测用例": store.replace_eval_cases(cases)}


# ----------------------------------------------------------------------
# 四、历史 jsonl 数据（迁移，不丢老数据）
# ----------------------------------------------------------------------
def import_legacy() -> dict:
    """把演示版写下的 tickets.jsonl / traces.jsonl 导入数据库（按主键去重，可重复执行）。"""
    n_t, n_r = 0, 0

    if os.path.exists(TICKET_FILE):
        for line in open(TICKET_FILE, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                t = json.loads(line)
            except ValueError:
                continue
            ts = t.get("time") or store.now()
            cur = db.execute(
                "INSERT OR IGNORE INTO tickets(ticket_id,location,category,description,urgency,"
                "status,contact,source,image_path,vision_json,created_at,updated_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (t.get("ticket_id"), t.get("location", ""), t.get("category", ""),
                 t.get("description", ""), t.get("urgency", "一般"), t.get("status", "已受理"),
                 t.get("contact", ""), t.get("source", "text"), t.get("image_path", ""),
                 json.dumps(t.get("vision") or {}, ensure_ascii=False), ts, ts))
            if cur.rowcount:
                db.execute("INSERT INTO ticket_events(ticket_id,old_status,new_status,note,created_at)"
                           " VALUES(?,?,?,?,?)",
                           (t.get("ticket_id"), "", t.get("status", "已受理"), "历史数据迁移", ts))
                n_t += 1

    if os.path.exists(TRACE_FILE):
        for line in open(TRACE_FILE, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            before = (db.query_one("SELECT COUNT(*) AS n FROM traces") or {}).get("n", 0)
            store.save_trace(r)
            after = (db.query_one("SELECT COUNT(*) AS n FROM traces") or {}).get("n", 0)
            n_r += (after - before)

    return {"迁移工单": n_t, "迁移观测记录": n_r}


# ----------------------------------------------------------------------
# 四·五、初始账号（登录身份的来源）
# ----------------------------------------------------------------------
# 四个演示身份，覆盖校园办事的完整角色链路（参考 LabWise 的分层思路）：
#   学生（只能看自己的工单）→ 教师（看全校进度、联系方式脱敏）
#   → 维修工（完成派单中的工单）→ 管理员（受理台：派单、取消、观测与审计）。
# 密码随机生成，写到项目根目录的 初始账号.txt（服务器上 600 权限）——
# 不进代码库、不进聊天记录。想换成自己的密码：user passwd <账号>。
DEMO_ACCOUNTS = [
    {"user_id": "2535102030243", "name": "张俊楷", "role": "学生",
     "dept": "25级软件技术2班 信息与智能工程学院"},
    {"user_id": "teacher01", "name": "李老师", "role": "教师",
     "dept": "信息与智能工程学院"},
    {"user_id": "worker01", "name": "维修师傅", "role": "维修工",
     "dept": "后勤保障处 维修班组"},
    {"user_id": "houqin", "name": "后勤受理台", "role": "管理员",
     "dept": "后勤保障处"},
]


def seed_accounts() -> dict:
    """
    建初始账号（已存在就跳过，绝不覆盖已有账号的密码 —— 免得把人家改过的密码冲掉）。
    返回里的"初始密码文件"告诉运维去哪儿取密码。
    """
    from backend import auth

    users_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    pw_file = os.path.join(users_dir, "初始账号.txt")
    created, existed = [], []
    lines = []

    for a in DEMO_ACCOUNTS:
        if store.get_user(a["user_id"]):
            existed.append(a["user_id"])
            continue
        pwd = auth.gen_password()
        salt, digest, iters = auth.hash_password(pwd)
        store.upsert_user(a["user_id"], a["name"], a["role"], a["dept"], salt, digest, iters)
        created.append(a["user_id"])
        lines.append(f"{a['user_id']}\t{pwd}\t{a['name']}\t{a['role']}\t{a['dept']}")

    if lines:
        head = ("# 校园办事通 · 初始账号（本文件含明文密码，仅限本机/服务器管理员查看）\n"
                "# 登录后请尽快修改：python3 -m backend.cli user passwd <账号>\n"
                "# 账号\t密码\t姓名\t角色\t班级/部门\n")
        # 追加而不是覆盖：重复 seed 不会把上一次的密码弄丢
        old = ""
        if os.path.exists(pw_file):
            try:
                old = open(pw_file, encoding="utf-8").read()
            except OSError:
                old = ""
        with open(pw_file, "w", encoding="utf-8") as f:
            f.write(old if old.strip() else head)
            if old and not old.endswith("\n"):
                f.write("\n")
            f.writelines("\n".join(lines) + "\n")
        try:
            os.chmod(pw_file, 0o600)      # Linux 上只有自己能读；Windows 上无效果，不影响
        except OSError:
            pass

    return {"账号": f"新建 {len(created)}（{('、'.join(created)) or '无'}）"
            + (f"，已存在 {len(existed)}" if existed else ""),
            "初始密码文件": pw_file if created else "（无新账号，未改动）"}


# ----------------------------------------------------------------------
# 五、一键种子
# ----------------------------------------------------------------------
def seed_all() -> dict:
    """建表 + 导入全部真实数据。可重复执行（每次都是"按文件现状重建"）。"""
    db.init_db()
    summary = {}
    summary.update(seed_kb())
    summary.update(seed_policies())
    summary.update(seed_eval_cases())
    summary.update(import_legacy())
    summary.update(seed_accounts())
    summary["数据库"] = db.db_path()
    summary["数据库大小(KB)"] = round(db.db_size_bytes() / 1024, 1)
    return summary


def main():
    """直接 `python backend/seed.py` 也能跑。"""
    for k, v in seed_all().items():
        print(f"  {k:<14} {v}")


if __name__ == "__main__":
    main()
