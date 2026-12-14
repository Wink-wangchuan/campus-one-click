"""Test the evaluator with fixtures only, never call an online endpoint here."""
import json
import unittest
from live_eval import score, score_auto, summary, ROOT


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.case = json.loads((ROOT / "data/live_cases.json").read_text(encoding="utf-8"))[1]
        self.reply = dict(provider="agentarts", workflow="xuegongzhushou", degraded=False,
                          tools=["mcp:plan_service"],
                          mcp=dict(tool="plan_service", status="ok",
                                   plan=dict(status="matched", service="奖助学金申请")),
                          answer="本专科生国家奖学金 10,000 元。出处：《xg-06_奖助学金与困难认定指南.md》")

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
