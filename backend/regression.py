"""独立离线回归。预期值单独维护，不从被测规则、FAQ 答案或模型生成。"""
from collections import defaultdict

from backend.conversation import resolve
from backend.materials import normalize
from backend.recommendations import summarize
from decision import decide, extract_profile
from workflow import lookup_faq, _aid_amounts, detect_intent

# 首列同时检查来源，末列检查关键结论。
GUIDES = """jw-01|在读证明最快多久能拿到|在读证明多久能开出来|申请在读证明需要多久|开在读证明要多久|在读证明多久能办好|1 个工作日
jw-01|成绩单每学期免费几份|成绩单免费几份|成绩单每学期可以免费打印几份|免费 2 份
jw-01|成绩刚公布觉得分数不对怎么办|5 个工作日
jw-01|考试当天生病来不及提前申请缓考怎么办|3 个工作日
jw-01|档案可以自己带走吗|不接受个人自带
jw-06|休学期满忘记复学怎么办|联系辅导员
jw-06|毕业审核什么时候开始|第 12 周
jw-06|毕业证丢了能补原件吗|不能补发原件
ts-04|图书馆几点开门、几点关门|图书馆几点开门|图书馆几点关门|图书馆开放时间|图书馆什么时候开放|8:00-22:00
ts-04|本科生一次能借几本书|10 册
ts-04|图书可以续借几次|2 次
ts-04|图书逾期一天多少钱|0.2 元
ts-04|研讨间怎么预约|最少 3 人
xg-02|请假 3 天以内由谁审批|请假三天以内由谁审批|请假三天谁批|请假3天谁审批|辅导员审批
xg-02|病假证明什么时候交|返校后补交
xg-06|国家奖学金一年多少钱|国家奖学金多少钱|本专科生国家奖学金一年多少钱|国奖一年多少钱|10000 元
xg-06|国家励志奖学金一年多少钱|国家励志奖学金多少钱|本专科生国家励志奖学金一年多少钱|6000 元
xg-06|国家助学金分几档，分别是多少钱|特困 2350 元、困难 1850 元、一般困难 1400 元
xg-06|国家奖学金和国家励志奖学金能同时拿吗|不可同时获得
xg-06|困难认定结果有效期多久|一个学年
xg-06|申请助学金一定要先做困难认定吗|前提
hq-06|场地预约要提前几天提交|场地预约要提前几天|场地预约需要提前多久提交|预约场地要提前几天|提前 1 天
hq-06|宿舍调换一般多久办完|换宿舍要多久|宿舍调换需要多久|3 个工作日
hq-06|调换宿舍需要先协商吗|协商一致
hq-06|假期可以留宿吗|提前申请
xk-05|校园卡丢了怎么挂失|校园卡怎么挂失|一卡通丢了怎么挂失|挂失
xk-05|补办校园卡要多少钱|校园卡补办多少钱|补办校园卡多少钱|20 元
xk-05|临时卡能用几天|7 天
xk-05|校园卡一次最多充多少钱|500 元"""

PASS = dict(grade=2, avg_score=80, gpa_rank_pct=10, comprehensive_rank_pct=10,
            failed_courses=0, discipline="无", poverty_certified=True, gpa=2.5,
            transfer_exam=True, transfer_quota=True, credits_ok=True, defense_ok=True)
FAIL = dict(grade=1, avg_score=79.99, gpa_rank_pct=10.01, comprehensive_rank_pct=10.01,
            failed_courses=1, discipline="有", poverty_certified=False, gpa=2.49,
            transfer_exam=False, transfer_quota=False, credits_ok=False, defense_ok=False)
POLICIES = {
    "国家奖学金": "grade gpa_rank_pct comprehensive_rank_pct failed_courses discipline",
    "国家励志奖学金": "grade discipline avg_score failed_courses poverty_certified",
    "国家助学金": "poverty_certified discipline",
    "生源地信用助学贷款": "poverty_certified",
    "转专业资格": "gpa discipline failed_courses transfer_exam transfer_quota",
    "毕业资格审核": "credits_ok failed_courses defense_ok discipline",
}
PROFILES = [
    ("综测其实是前12%", {"comprehensive_rank_pct": 12}), ("我挂了两门", {"failed_courses": 2}),
    ("我有一门课挂科", {"failed_courses": 1}), ("均分82", {"avg_score": 82}),
    ("大二", {"grade": 2}), ("大三", {"grade": 3}), ("绩点2.50", {"gpa": 2.5}),
    ("成绩前8%", {"gpa_rank_pct": 8}), ("综测前9％", {"comprehensive_rank_pct": 9}),
    ("未进入前10%", {}), ("无挂科", {"failed_courses": 0}), ("挂了2门", {"failed_courses": 2}),
    ("已通过困难认定", {"poverty_certified": True}), ("未通过困难认定", {"poverty_certified": False}),
    ("是否通过困难认定", {}), ("没有违纪", {"discipline": "无"}), ("有违纪", {"discipline": "有"}),
    ("学分未修满", {"credits_ok": False}), ("答辩通过", {"defense_ok": True}),
    ("转入学院考核未通过", {"transfer_exam": False}), ("没有名额", {"transfer_quota": False}),
]


def _policy(name, profile, status, missing=None):
    out = decide(name, profile)
    rows = out["details"][status]
    return (len(rows) == 1 and rows[0]["name"] == name and bool(rows[0]["source"])
            and rows[0]["missing_fields"] == ([missing] if missing else []))


def _turn(q, expected, kept):
    _, _, prior, _ = resolve("我大二，成绩前8%，能申请国家奖学金吗？", {}, {})
    query, fields, state, continued = resolve(q, {}, prior)
    if not kept:
        return not continued and state.get("topic", "") == expected and "gpa_rank_pct" not in fields
    if continued != "国家奖学金" or "国家奖学金" not in query:
        return False
    return (fields == expected and
            detect_intent(query)["intent"] == ("decision" if fields else "consult"))


def cases():
    for kind, questions in {
        "greeting": ("你好", "您好呀！👋", "早上好", "Hello！"),
        "presence": ("在吗？", "有人在吗"),
        "identity": ("你是谁？", "你好，介绍一下你自己"),
        "help": ("你能做什么", "你可以帮我做什么？"),
        "thanks": ("谢谢", "好的，谢谢你！"),
        "ack": ("知道了",),
        "bye": ("再见",),
        "reset": ("换个话题",),
        "clarify": ("我想办事",),
        "scope": ("今天天气怎么样", "讲个笑话"),
    }.items():
        for q in questions:
            yield "日常对话", q, lambda q=q, k=kind: detect_intent(q).get("kind") == k
    for q, expected in (
        ("你好，我想申请奖学金", "consult"), ("在吗？请假三天谁批？", "consult"),
        ("谢谢，校园卡怎么挂失", "consult"), ("天气会影响考试安排吗", "consult"),
        ("你好，宿舍漏水帮我报修", "repair"), ("您好，我大二能申请国家奖学金吗", "decision"),
    ):
        yield "混合诉求", q, lambda q=q, e=expected: detect_intent(q)["intent"] == e
    for line in GUIDES.splitlines():
        doc, *questions, fact = line.split("|")
        for q in questions:
            yield "指南与出处", q, lambda q=q, d=doc, f=fact: (
                (r := lookup_faq(q)) is not None and r["doc_id"] == d and f in r["answer"])
    for q in ("成绩单", "国家奖学金和学校奖学金多少钱", "请假五天谁批", "图书馆寒假几点开门",
              "校园卡失效怎么办", "图书馆几点开门？还可以借几本书", "奖学金", "研究生国奖一年多少钱"):
        yield "避免误答", q, lambda q=q: lookup_faq(q) is None
    for name, keys in POLICIES.items():
        valid = {k: PASS[k] for k in keys.split()}
        yield "资格边界", name + " · 临界达标", lambda n=name, v=valid: _policy(n, v, "eligible")
        for key in valid:
            bad = dict(valid, **{key: FAIL[key]})
            partial = {k: v for k, v in valid.items() if k != key}
            yield "资格边界", name + " · 未达 " + key, lambda n=name, v=bad: _policy(n, v, "blocked")
            yield "缺项追问", name + " · 缺少 " + key, lambda n=name, v=partial, k=key: _policy(n, v, "need_info", k)
    for q, expected in PROFILES:
        yield "条件提取", q, lambda q=q, e=expected: extract_profile(q) == e
    for q, expected, keep in [
        ("综测前9%", dict(grade=2, gpa_rank_pct=8, comprehensive_rank_pct=9), True),
        ("更正，成绩前12%", dict(grade=2, gpa_rank_pct=12), True),
        ("没有挂科，无违纪", dict(grade=2, gpa_rank_pct=8, failed_courses=0, discipline="无"), True),
        ("需要哪些材料？", {}, True), ("换到图书馆，开门时间呢", "图书馆", False),
        ("国家助学金多少钱", "国家助学金", False), ("重新开始", "", False),
        ("那校园卡呢", "校园卡", False),
    ]:
        yield "多轮上下文", q, lambda q=q, e=expected, k=keep: _turn(q, e, k)
    for topic, q, doc in (
        ("在读证明", "那需要多久才能拿到？", "jw-01"), ("宿舍调换", "那几天办完呢", "hq-06"),
        ("场地预约", "需要提前多久申请", "hq-06"), ("成绩单", "每学期免费几份", "jw-01"),
        ("校园卡", "那怎么挂失", "xk-05"), ("国家奖学金", "那每年发多少钱", "xg-06"),
        ("国家励志奖学金", "那一年有多少钱", "xg-06"),
        ("在读证明", "那加急要多久", None), ("在读证明", "那节假日要几天", None),
        ("国家奖学金", "那研究生一年多少钱", None),
    ):
        yield "追问直答", topic + " · " + q, lambda t=topic, q=q, doc=doc: (
            (lookup_faq(resolve(q, {}, {"topic": t}, fast=True)[0]) or {}).get("doc_id") == doc)
    for kind, field, raw, expected in (
        ("transcript", "avg_score", 0, 0), ("transcript", "avg_score", 101, None),
        ("transcript", "failed_courses", 1.5, None), ("transcript", "gpa_rank_pct", "8%", 8),
        ("transcript", "academic_year", "2025-2028", None), ("transcript", "grade", True, None),
        ("award", "award", "一等奖", "一等奖"), ("award", "award", "未知内容", None),
        ("hardship", "level", "特困", "特别困难"), ("hardship", "poverty_certified", True, None),
        ("student_card", "grade", "大二", 2), ("student_card", "grade", "二年级", 2),
        ("student_card", "grade", 2, 2), ("student_card", "id", "隐私字段", None),
    ):
        data = {"readable": True, "kind": kind, field: raw}
        yield "材料字段校验", f"{kind} · {field} · {raw}", lambda d=data, f=field, e=expected: (
            normalize(d["kind"], d)["fields"] == ({} if e is None else {f: e}))
    for month, name in ((12, "转专业资格"), (9, "国家奖学金"), (7, "生源地信用助学贷款")):
        yield "政策推荐", f"{month} 月排序", lambda m=month, n=name: (
            (r := summarize(decide("全部项目", PASS), m))["items"][0]["name"] == n and len(r["conflicts"]) == 1)
    for q in ("专科国家助学金每学期多少钱", "本校困难生助学金分几档", "特困助学金金额"):
        yield "助学金口径", q, lambda q=q: any(
            all(text in p["amount"] for text in ("2350", "1850", "1400", "学期")) for p in _aid_amounts(q))
    for q in ("研究生国家助学金多少钱", "退役士兵国家助学金标准", "助学贷款利率多少"):
        yield "助学金口径", q, lambda q=q: not _aid_amounts(q)


def run():
    rows = []
    groups = defaultdict(list)
    for index, (category, label, check) in enumerate(cases(), 1):
        try:
            ok = bool(check())
            detail = "通过" if ok else "与固定预期不一致"
        except Exception as exc:
            ok, detail = False, type(exc).__name__
        groups[category].append(ok)
        rows.append({"id": f"R{index:03}", "category": category, "question": label, "passed": ok,
                     "evaluators": {"离线回归": {"通过": ok, "说明": detail}}})
    passed = sum(r["passed"] for r in rows)
    rate = round(100 * passed / len(rows), 1)
    return {"suite": "regression", "用例数": len(rows), "通过数": passed, "总体通过率": rate,
            "评估器通过率": {"离线回归": rate}, "明细": rows,
            "按类别通过率": {k: round(100 * sum(v) / len(v), 1) for k, v in groups.items()}}
