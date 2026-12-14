"""只读线上回归。使用演示学生账号，独立会话，不创建工单或申请。"""
import argparse
import base64
import concurrent.futures
import json
import math
import os
import re
import statistics
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def score(case, reply):
    text = re.sub(r"[\s*,，]", "", reply.get("answer") or "")
    tool = reply.get("mcp") or {}
    plan = tool.get("plan") or {}
    citation = re.split(r"出处|参考依据|资料来源|参考来源", text)[-1]
    if citation == text:
        citation = "".join(re.findall("《[^》]+》", text))
    return {
        "cloud": reply.get("provider") == "agentarts" and reply.get("degraded") is False,
        "route": reply.get("workflow") == case["route"],
        "fact": bool(re.search(case["fact"], text)),
        "source": bool(re.search(case["source"], citation, re.I)),
        "current": not (case["id"] in ("XG1", "XG2", "XG3") and
                        re.search(r"(?<!\d)[85]000元|八千元|五千元", text)),
        "tool": tool.get("status") == "ok" and tool.get("tool") == "plan_service"
                and "mcp:plan_service" in (reply.get("tools") or []),
        "action": plan.get("status") == ("matched" if case["service"] else "guide")
                  and plan.get("service", "") == case["service"],
    }


def score_auto(case, reply):
    checks = score(case, reply)
    if case.get("auto_provider") != "faq":
        return checks
    del checks["cloud"]
    checks["route"] = (reply.get("provider") == "faq" and not reply.get("workflow")
                       and reply.get("degraded") is False)
    if not case["service"]:
        checks["tool"] = not reply.get("mcp") and not reply.get("tools")
        checks["action"] = not reply.get("action")
    return checks


def summary(rows):
    times = sorted(r["elapsed_ms"] for r in rows if r["checks"].get("cloud"))
    return dict(passed=sum(all(r["checks"].values()) for r in rows), total=len(rows),
                cloud=len(times), median_ms=statistics.median(times) if times else None,
                p95_ms=times[math.ceil(.95 * len(times)) - 1] if times else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--jobs", choices=[1, 2], type=int, default=1)
    parser.add_argument("--auto", action="store_true", help="按网页默认模式评测，分列指南和云端耗时")
    parser.add_argument("--vision", action="store_true", help="另测一张报修样图，只预览")
    parser.add_argument("--live", required=True, action="store_true")
    args = parser.parse_args()

    def post(endpoint, payload, token=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        req = urllib.request.Request(args.base_url.rstrip("/") + "/api/" + endpoint,
                                     json.dumps(payload).encode(), headers)
        with urllib.request.urlopen(req, timeout=245) as response:
            return json.load(response)

    token = post("auth/login", dict(username="student", password=os.getenv(
        "CAMPUS_DEMO_PASSWORD", "123456")))["data"]["token"]

    def run(case):
        start = time.perf_counter()
        row = {"id": case["id"]}
        try:
            reply = post("ai/chat", dict(question=case["question"], no_ticket=True,
                                         mode="auto" if args.auto else "detail",
                                         conversation_id=uuid.uuid4().hex), token)
            row.update({k: reply.get(k) for k in ("provider", "workflow", "degraded", "trace_id",
                                                  "mcp", "answer", "latency_ms", "tools")})
            row["checks"] = (score_auto if args.auto else score)(case, reply)
        except Exception as exc:
            row.update(error=type(exc).__name__, checks={"request": False})
        row["elapsed_ms"] = round((time.perf_counter() - start) * 1000)
        print(case["id"], row["elapsed_ms"], [k for k, v in row["checks"].items() if not v], flush=True)
        return row

    cases = json.loads((ROOT / "data/live_cases.json").read_text(encoding="utf-8"))
    report = {"rows": []}

    def save():
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    with concurrent.futures.ThreadPoolExecutor(args.jobs) as executor:
        for row in executor.map(run, cases):
            report["rows"].append(row)
            save()
    if args.auto:
        rows = report["rows"]
        timings = {}
        for provider in ("faq", "agentarts", "all"):
            times = sorted(r["elapsed_ms"] for r in rows if provider == "all" or r.get("provider") == provider)
            if times:
                timings[provider] = dict(n=len(times), median_ms=statistics.median(times),
                                         p95_ms=times[math.ceil(.95 * len(times)) - 1])
        report["summary"] = dict(mode="auto", passed=sum(all(r["checks"].values()) for r in rows),
                                 total=len(rows), timings=timings)
    else:
        report["summary"] = summary(report["rows"])
    save()
    print(report["summary"], flush=True)
    if args.vision:
        photo = ROOT / "campus-web/public/scene-01.jpg"
        result = post("ai/upload", dict(preview_only=True, filename=photo.name,
                      data_b64=base64.b64encode(photo.read_bytes()).decode()), token)
        vision = report["vision"] = result["vision"]
        report["vision_pass"] = (vision.get("backend") == "vision_api"
                                 and vision.get("fault_type") == "水电"
                                 and vision.get("urgency") == "紧急")
        save()
        print("vision_pass", report["vision_pass"])
    return int(report["summary"]["passed"] != len(cases) or not report.get("vision_pass", True))


if __name__ == "__main__":
    raise SystemExit(main())
