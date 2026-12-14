"""对比规则文件、数据库、指南及已归档版本。没有云端校验凭据时只报告待核验。"""
import hashlib
import json
import os
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from collections import defaultdict

from config import SCHOOL_DIR
from backend import db, store
from knowledge_base import KnowledgeBase
from policy_rules import load_policies

BASE = Path(__file__).resolve().parents[1]
ARCHIVE = Path(SCHOOL_DIR) / "policy-versions.json"
GUIDES = {"P1": "xg-06", "P2": "xg-06", "P3": "xg-06", "P4": "xg-06", "P5": "jw-06", "P6": "jw-06"}


def digest(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()[:16]


def guide_index(rows):
    by_doc = defaultdict(list)
    for doc, section, text in rows:
        by_doc[doc.split("_")[0]].append((section, text))
    return {k: digest(sorted(v)) for k, v in by_doc.items()}


def sources():
    kb = KnowledgeBase().build()
    guides = guide_index((c.doc_id, c.section, c.text) for c in kb.chunks)
    for p in load_policies()["policies"]:
        guide = guides.get(GUIDES.get(p["id"]))
        yield p, guide, digest([p, guide])


def record(note):
    history = json.loads(ARCHIVE.read_text(encoding="utf-8")) if ARCHIVE.exists() else {}
    for p, guide, version in sources():
        previous = history.setdefault(p["id"], [])
        if not previous or previous[-1]["version"] != version:
            previous.append(dict(version=version, recorded=datetime.now(timezone(timedelta(hours=8))).date().isoformat(),
                                 note=note, rule=p, guide=guide))
    ARCHIVE.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def reminder(meta, version, today):
    if meta.get("verified_version") != version or not meta.get("notice") or not meta.get("checked"):
        return ""
    try:
        checked = date.fromisoformat(meta["checked"])
        end = date.fromisoformat(meta["closes"])
        start = date.fromisoformat(meta["opens"])
    except (KeyError, TypeError, ValueError):
        return ""
    if checked > today or not start <= today <= end:
        return ""
    days = (end - today).days
    return ("今天截止" if not days else f"距截止 {days} 天") if days <= 7 else ""


def report():
    history = json.loads(ARCHIVE.read_text(encoding="utf-8")) if ARCHIVE.exists() else {}
    path = Path(os.environ.get("CAMPUS_POLICY_NOTICES", BASE / "keys/policy-notices.json"))
    notices = json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}
    today = datetime.now(timezone(timedelta(hours=8))).date()
    rules = {r["id"]: r for r in store.load_policies_dict().get("policies", [])}
    chunks = db.query("SELECT doc_id,section,text FROM kb_chunks")
    guides = guide_index((r["doc_id"], r["section"], r["text"]) for r in chunks)
    rows = []
    for p, guide, version in sources():
        key = p["id"]
        meta = notices.get(key, {})
        versions = history.get(key, [])
        checks = {"规则入库": p == rules.get(key), "指南入库": bool(guide and guide == guides.get(GUIDES.get(key))),
                  "版本归档": bool(versions and versions[-1]["version"] == version)}
        verified = all(checks.values()) and meta.get("verified_version") == version and bool(meta.get("checked") and meta.get("notice"))
        rows.append(dict(id=key, name=p["name"], version=version, checks=checks,
                         history=list(reversed(versions)), source=p["source"], deadline=p["deadline"],
                         materials=p["materials"], scope="本专科" if key in ("P1", "P2") else "以校内通知为准",
                         cloud="已登记核对" if meta.get("cloud_version") == version and meta.get("cloud_checked") else "待核验",
                         cloud_checked=meta.get("cloud_checked") if meta.get("cloud_version") == version else "",
                         checked=meta.get("checked") if verified else "",
                         notice=meta.get("notice") if verified else "",
                         opens=meta.get("opens") if verified else "", closes=meta.get("closes") if verified else "",
                         reminder=reminder(meta, version, today) if verified else ""))
    return rows


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", required=True, help="归档本次变更及说明")
    record(parser.parse_args().record)
