"""Test the evaluator with fixtures only, never call an online endpoint here."""
import json
import unittest
from live_eval import guide_cases, score_guide, score, score_auto, score_aid, AID_CASES, summary, ROOT


class EvaluationTests(unittest.TestCase):
    def test_guide_evaluation_rejects_fallback_wrong_route_and_fake_citation(self):
        cases = guide_cases()
        self.assertEqual([c["mode"] for c in cases], ["auto"] * 7 + ["detail"] * 4)
        case = cases[7]
        reply = dict(provider="agentarts", workflow="houqinzhushou", degraded=False,
                     answer="限速 20 公里/小时。出处：《后勤办事指南》")
        self.assertTrue(all(score_guide(case, reply).values()))
        for changes in [dict(degraded=True), dict(workflow=""), dict(provider="faq"),
                        dict(answer="后勤办事指南限速20公里/小时"), dict(answer="120公里。出处：《后勤办事指南》")]:
            self.assertFalse(all(score_guide(case, {**reply, **changes}).values()))

    def setUp(self):
        self.case = json.loads((ROOT / "data/live_cases.json").read_text(encoding="utf-8"))[1]
        self.reply = dict(provider="agentarts", workflow="xuegongzhushou", degraded=False,
                          tools=["mcp:plan_service"],
                          mcp=dict(tool="plan_service", status="ok",
                                   plan=dict(status="matched", service="奖助学金申请")),
                          answer="本专科生国家奖学金 10,000 元。出处：《xg-06_奖助学金与困难认定指南.md》")

    def test_aid_average_limit_and_source(self):
        for case, answer in zip(AID_CASES, ["平均 3700 元，2500—5000 元，可分 2—3 档。",
                                             "最高可贷 2 万元。"]):
            rep = dict(self.reply, answer=answer + "出处：《学工办事指南》")
            self.assertTrue(all(score_aid(case, rep).values()))
            for alt in [dict(rep, provider="policy"), dict(rep, answer=answer),
                        dict(rep, answer=rep["answer"]+"另有 3300 元。"),
                        dict(rep, answer=rep["answer"]+"一等 4500、二等 3300、三等 2000")]:
                self.assertFalse(all(score_aid(case, alt).values()))
        self.assertFalse(score_aid(AID_CASES[1], {"answer": "一般为20000元。"})["fact"])

    def test_campus_grant_requires_semester_and_correct_tiers(self):
        case = next(c for c in AID_CASES if c["id"] == "AID-CAMPUS")
        answer = "学生提供的参考，每人每学期：特困2350元、困难1850元、一般困难1400元。出处：《学工办事指南》"
        self.assertTrue(all(score_aid(case, dict(self.reply, answer=answer)).values()))
        for wrong in [answer.replace("每学期", "每年"), answer.replace("1850", "1400"),
                      answer.replace("学生提供的参考", "固定发放")]:
            self.assertFalse(score_aid(case, dict(self.reply, answer=wrong))["fact"])

    def test_aid_cross_check_requires_both_sources(self):
        case = next(c for c in AID_CASES if c["id"] == "AID-CROSS")
        body = "平均 3700 元，高校在 2500—5000 元内确定，可分 2—3 档。"
        for refs in ("《学工办事指南》", "《奖助学金与困难认定指南》"):
            self.assertFalse(score_aid(case, dict(self.reply, answer=body + "出处：" + refs))["source"])
        both = body + "出处：《学工办事指南》《奖助学金与困难认定指南》"
        self.assertTrue(all(score_aid(case, dict(self.reply, answer=both)).values()))

    def test_auto_route_preserves_evidence_and_separates_providers(self):
        fast = dict(self.reply, provider="faq", workflow="")
        self.assertTrue(all(score_auto(self.case, fast).values()))
        self.assertFalse(all(score(self.case, fast).values()))
        for wrong in (self.reply, dict(fast, answer="10000元"), dict(fast, tools=[]),
                      dict(fast, workflow="xuegongzhushou")):
            self.assertFalse(all(score_auto(self.case, wrong).values()))
        self.assertFalse(all(score_auto(dict(self.case, auto_provider="agentarts"), fast).values()))

    def test_must_have_citation_and_trace(self):
        self.assertTrue(all(score(self.case, self.reply).values()))
        for changes in (dict(provider="local"), dict(workflow=""), dict(degraded=True),
                        dict(tools=[]), dict(mcp=None),
                        dict(answer="奖助学金申请，10000元"),
                        dict(answer=self.reply["answer"] + "励志奖学金 5000 元")):
            self.assertFalse(all(score(self.case, dict(self.reply, **changes)).values()))

    def test_guide_title_and_file_name_are_both_citations(self):
        for title in ("奖助学金与家庭经济困难认定指南", "奖助学金与困难认定指南"):
            reply = dict(self.reply, answer="国家奖学金 10000 元。出处：《" + title + "》")
            self.assertTrue(score(self.case, reply)["source"])
        self.assertFalse(score(self.case, dict(self.reply, answer="国家奖学金 10000 元。出处：《图书馆服务指南》"))["source"])

    def test_request_errors_count_as_failure(self):
        rows = [dict(checks=dict(request=False), elapsed_ms=2)]
        self.assertIsNone(summary(rows)["p95_ms"])
        rows += [dict(checks=score(self.case, self.reply), elapsed_ms=t) for t in (9, 5)]
        self.assertEqual(summary(rows), dict(passed=2, total=3, cloud=2, median_ms=7, p95_ms=9))

    def test_general_eval_rejects_extra_policies_or_writes(self):
        from types import SimpleNamespace
        from evaluation import ev_decision, ev_tool_call
        case = SimpleNamespace(expect_eligible=["国家奖学金"], expect_blocked=None, expect_tool=None)
        extra = {"decision": {"eligible": ["国家奖学金", "毕业资格审核"]}}
        self.assertFalse(ev_decision(case, extra)[0])
        self.assertTrue(ev_tool_call(case, self.reply)[0])
        self.assertFalse(ev_tool_call(case, dict(self.reply, tools=["mcp:plan_service", "write"]))[0])
