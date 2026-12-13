# -*- coding: utf-8 -*-
"""
db.py —— 数据库连接与建表
================================================================
【这个文件干什么】
  管住"怎么连库、怎么建表、怎么保证并发安全"这三件事。所有 SQL 都从这里出去，
  其他模块不直接 import sqlite3（分层：业务代码不关心底层用什么数据库）。

【为什么这么写】
  1) 零依赖：sqlite3 是 Python 标准库。服务器上不装任何包也能跑起来，
     这一点对我们很关键 —— 答辩现场网络不好时，`python -m backend.cli serve` 就能起服务。
  2) WAL 模式：SQLite 默认写的时候会把整个库锁住。开启 WAL（Write-Ahead Logging）后
     读写可以并发 —— 演示页面一边有人在报修（写）、一边有人在刷新指标（读），不会互相卡。
  3) 每个线程一个连接：sqlite3 的连接对象不能跨线程共享。
     我们的 HTTP 服务是多线程的，所以用 threadlocal 给每个线程各发一个连接。
  4) row_factory = sqlite3.Row：查出来的行可以按列名取值（row["ticket_id"]），
     不用记住列的顺序，代码更好读也不容易因为改表而出错。
================================================================
"""

import os
import sqlite3
import threading
from contextlib import contextmanager

from config import DB_FILE, DATA_DIR

# 表结构文件放在同目录（backend/schema.sql）
SCHEMA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")

# 每个线程一个连接（见文件头说明 3）
_local = threading.local()


def db_path() -> str:
    """当前使用的数据库文件路径（打印/排查用）。"""
    return DB_FILE


def get_conn() -> sqlite3.Connection:
    """取当前线程的连接；没有就建一个。"""
    conn = getattr(_local, "conn", None)
    if conn is not None and getattr(_local, "conn_path", None) == DB_FILE:
        return conn
    if conn is not None:
        close_connection()
    os.makedirs(os.path.dirname(DB_FILE) or DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_FILE, timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    # WAL：读写并发；    foreign_keys：让 ON DELETE CASCADE 真的生效
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA synchronous=NORMAL")
    _local.conn = conn
    _local.conn_path = DB_FILE
    return conn


def close_connection():
    conn = getattr(_local, "conn", None)
    if conn is not None:
        _local.conn = None
        _local.conn_path = None
        conn.close()


@contextmanager
def tx(immediate: bool = False):
    """
    事务：with tx(): ... —— 出错自动回滚。
    为什么需要：建工单要同时写 tickets 和 ticket_events 两张表，
    必须"要么都成功、要么都不写"，否则会出现"有工单但查不到流转记录"的脏数据。
    """
    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
    try:
        yield conn
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def init_db(verbose: bool = False) -> dict:
    """
    建表（幂等：已存在就跳过）。返回各张表的行数统计。
    什么时候调用：服务启动时自动调一次；也可以手动 `python -m backend.cli init`。
    """
    conn = get_conn()
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        conn.executescript(f.read())
    with tx(immediate=True) as conn:
        # Existing deployments keep their rows. Historical records have no known owner.
        for table, columns in {
            "tickets": {"owner_id": "TEXT", "request_id": "TEXT",
                        "rating": "INTEGER", "rating_note": "TEXT", "rated_at": "TEXT"},
            "uploads": {"owner_id": "TEXT", "vision_json": "TEXT"},
            "users": {"status": "TEXT NOT NULL DEFAULT 'active'"},
        }.items():
            existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
            for name, sql_type in columns.items():
                if name not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tickets_owner ON tickets(owner_id, created_at)")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_tickets_request "
                     "ON tickets(owner_id, request_id) WHERE request_id IS NOT NULL")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_uploads_path ON uploads(stored_path)")
    stats = counts()
    if verbose:
        print(f"[db] 数据库就绪：{DB_FILE}")
        for k, v in stats.items():
            print(f"     {k:<14} {v} 行")
    return stats


def counts() -> dict:
    """各表行数（状态页/健康检查用）。"""
    conn = get_conn()
    out = {}
    for t in ("kb_docs", "kb_chunks", "policies", "tickets", "ticket_events",
              "traces", "decisions", "eval_cases", "eval_runs", "uploads", "account_requests"):
        try:
            out[t] = conn.execute(f"SELECT COUNT(*) AS c FROM {t}").fetchone()["c"]
        except sqlite3.OperationalError:
            out[t] = 0        # 表还没建（没 init 过）
    return out


def query(sql: str, args: tuple = ()) -> list:
    """查询，返回 list[dict]（比 Row 更好序列化成 JSON）。"""
    rows = get_conn().execute(sql, args).fetchall()
    return [dict(r) for r in rows]


def query_one(sql: str, args: tuple = ()):
    """查询一行，没有就返回 None。"""
    row = get_conn().execute(sql, args).fetchone()
    return dict(row) if row else None


def execute(sql: str, args: tuple = ()):
    """写操作（单条，自动提交）。"""
    return get_conn().execute(sql, args)


def db_size_bytes() -> int:
    """数据库文件大小（含 WAL），状态页显示用。"""
    total = 0
    for suffix in ("", "-wal", "-shm"):
        p = DB_FILE + suffix
        if os.path.exists(p):
            total += os.path.getsize(p)
    return total
