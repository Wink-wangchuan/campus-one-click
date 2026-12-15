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


# 这些问法走知识工作流，避免由应用侧的金额规则提前作答。仍须核验实际提供方。
GRANT_FACT = (r"(?=.*平均.{0,18}3700元)(?=.*2500元?.{1,5}5000元)"
              r"(?=.*[2二两].{1,4}[3三](?:个)?档)")
AID_CASES = [
    dict(id="AID-GRANT", question="请依据学工指南，列出普通本专科生国家助学金每人每年的平均资助额、范围和分档，并注明出处。",
         fact=GRANT_FACT),
    dict(id="AID-LOAN", question="根据学工指南，全日制普通本专科生生源地信用助学贷款每人每年最高可以贷几元？请注明出处。",
         fact=r"(最高|上限|不超过).{0,20}(20000元|[2两二]万元)"),
    dict(id="AID-FAQ", question="学工办事指南常见问答里，全国本专科生国家助学金统一固定为三档吗？请列出年均资助额、区间、分档办法和出处。",
         fact=GRANT_FACT),
    dict(id="AID-CROSS", question="请核对学工办事指南和奖助学金与困难认定指南，说明本专科国家助学金年均补助、可选档次、上下界并给出处。",
         fact=GRANT_FACT),
    dict(id="AID-CAMPUS", question="按本校专科学工指南，国家助学金特困、困难、一般困难三档每学期分别发几元？请说明参考性质和出处。",
         fact=(r"(?=.*学期)(?=.*(?:参考|学生提供|以学校.{0,8}通知))"
               r"(?=.*(?:特困|特别困难)[^0-9]{0,12}2350元)(?=.*(?<!一般)(?<!特别)困难[^0-9]{0,12}1850元)"
               r"(?=.*一般困难[^0-9]{0,12}1400元)")),
]


def score_aid(case, reply):
    text = re.sub(r"[\s*,，]", "", reply.get("answer") or "")
    source = re.split(r"出处|参考依据|资料来源|参考来源", text)[-1]
    if source == text:
        source = "".join(re.findall("《[^》]+》", text))
    overview = bool(re.search(r"xg-02|学工办事指南|学生工作处办事指南", source, re.I))
    grants = bool(re.search(r"xg-06|奖助学金与(?:家庭经济)?困难认定指南", source, re.I))
    cited = overview or grants
    if case["id"] == "AID-CROSS":
        cited = overview and grants
    elif case["id"] == "AID-FAQ":
        cited = overview
    return {
        "cloud": reply.get("provider") == "agentarts" and reply.get("degraded") is False,
        "route": reply.get("workflow") == "xuegongzhushou",
        "fact": bool(re.search(case["fact"], text)),
        "source": cited,
        "current": not re.search(r"(?<!\d)(?:4500|3300|2000|16000)(?!\d)|四千五百|三千三百|一万六千", text),
    }


def guide_cases():
    # 限速题使用两个独立会话，防止重试成功覆盖首轮结果。
    examples = [
        ("traffic", "按后勤办事指南，校内机动车限速为多少公里每小时？请注明出处。", "后勤办事指南", r"(?<!\d)20(?:公里|千米|km)"),
        ("card", "补办期间临时校园卡有效期是多久？", "校园卡服务指南", r"(?<!\d)7天"),
        ("books", "本科生一次能借几本书？", "图书馆服务指南", r"(?<!\d)10册"),
        ("bills", "宿舍水电费有异议，几天内可以申请复核？", "水电充值与校园生活缴费指南", r"(?<!\d)5个?工作日"),
        ("parcel", "学校快递驿站几点关门？", "后勤办事指南", r"20[:：]00"),
        ("net", "校园网缴费后多久开通？", "水电充值与校园生活缴费指南", r"(?<!\d)10分钟"),
        ("transfer", "转专业第一学期绩点要求是多少？", "学籍异动与毕业事务指南", r"(?<!\d)2\.5(?!\d)"),
    ]
    cases = [dict(id=name, question=q, source=source, fact=fact, mode="auto")
             for name, q, source, fact in examples]
    return cases + [dict(cases[index], id=f"detail-{number}-{cases[index]['id']}", mode="detail")
                    for number, index in enumerate((0, 0, 1, 3), 1)]


def score_guide(case, reply):
    answer = re.sub(r"[\s*]", "", reply.get("answer") or "")
    parts = re.split("出处|参考依据|资料来源|参考来源", answer)
    route = ("faq", "") if case["mode"] == "auto" else ("agentarts", "houqinzhushou")
    return {
        "route": (reply.get("provider"), reply.get("workflow")) == route and reply.get("degraded") is False,
        "fact": bool(re.search(case["fact"], parts[0], re.I)),
        "source": len(parts) > 1 and case["source"] in parts[-1],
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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--guides", action="store_true", help="7 次默认指南直答与 4 次后勤详细问答，检查来源和事实")
    mode.add_argument("--aid", action="store_true", help="检验云端助学金、贷款、常见问答及两份指南的引文")
    mode.add_argument("--auto", action="store_true", help="按网页默认模式评测，分列指南和云端耗时")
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

    if args.guides:
        cases, evaluate = guide_cases(), score_guide
    elif args.aid:
        cases, evaluate = AID_CASES, score_aid
    else:
        cases = json.loads((ROOT / "data/live_cases.json").read_text(encoding="utf-8"))
        evaluate = score_auto if args.auto else score

    def run(case):
        start = time.perf_counter()
        row = {"id": case["id"], "mode": case.get("mode", "auto" if args.auto else "detail")}
        try:
            reply = post("ai/chat", dict(question=case["question"], no_ticket=True, request_id=uuid.uuid4().hex,
                                         mode=row["mode"], remember=args.guides,
                                         conversation_id=uuid.uuid4().hex), token)
            row.update({k: reply.get(k) for k in ("provider", "workflow", "degraded", "trace_id",
                                                  "mcp", "answer", "latency_ms", "first_ms", "tools")})
            row["checks"] = evaluate(case, reply)
        except Exception as exc:
            row.update(error=type(exc).__name__, checks={"request": False})
        row["elapsed_ms"] = round((time.perf_counter() - start) * 1000)
        print(case["id"], row["elapsed_ms"], [k for k, v in row["checks"].items() if not v], flush=True)
        return row

    report = {"rows": []}

    def save():
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    with concurrent.futures.ThreadPoolExecutor(args.jobs) as executor:
        for row in executor.map(run, cases):
            report["rows"].append(row)
            save()
    if args.auto or args.guides:
        rows = report["rows"]
        timings = {}
        for provider in ("faq", "agentarts", "all"):
            times = sorted(r["elapsed_ms"] for r in rows if provider == "all" or r.get("provider") == provider)
            if times:
                timings[provider] = dict(n=len(times), median_ms=statistics.median(times),
                                         p95_ms=times[math.ceil(.95 * len(times)) - 1])
        report["summary"] = dict(mode="guides" if args.guides else "auto", passed=sum(all(r["checks"].values()) for r in rows),
                                 total=len(rows), timings=timings)
    else:
        report["summary"] = summary(report["rows"])
    first = [row["first_ms"] for row in report["rows"]
             if row.get("provider") == "agentarts" and row.get("first_ms") is not None]
    if first:
        report["summary"]["first_body"] = dict(n=len(first), median_ms=statistics.median(first))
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
