"""Cross-entry regression tests. No network, no business writes."""
import unittest
from unittest.mock import patch

from backend import service
from campus_tools import plan_service
from decision import decide, extract_profile
from mcp_client import call_tool, ToolUnavailable
from mcp_server import handle

SAMPLE = dict(grade=2, avg_score=82, gpa_rank_pct=8, comprehensive_rank_pct=9,
              failed_courses=0, discipline="无", poverty_certified=True)


class DecisionTests(unittest.TestCase):
    def test_rank_independence(self):
        for absent in ("gpa_rank_pct", "comprehensive_rank_pct"):
            d = decide("国奖", {k: v for k, v in SAMPLE.items() if k != absent})
            self.assertEqual(d["need_info"], ["国家奖学金"])
            self.assertEqual(d["details"]["need_info"][0]["missing_fields"], [absent])
            self.assertFalse(d["eligible"] or d["conflicts"])

    def test_failed_course_prevents_positive_result(self):
        self.assertEqual(decide("国奖", dict(SAMPLE, failed_courses=1))["blocked"], ["国家奖学金"])

    def test_rank_thresholds(self):
        for key in ("gpa_rank_pct", "comprehensive_rank_pct"):
            for pct, group in [(10, "eligible"), (10.01, "blocked")]:
                d = decide("国家奖学金", {**SAMPLE, key: pct})
                self.assertEqual(d[group], ["国家奖学金"])
            for bad in (-5, 0, 110, False, "9"):
                with self.assertRaises(service.RequestError):
                    service.read_profile({"profile": {key: bad}})

    def test_distinct_rank_words_and_unknowns(self):
        self.assertEqual(extract_profile("综测排名前8%"), {"comprehensive_rank_pct": 8})
        self.assertEqual(extract_profile("成绩排名前9.1%，综合考评排名前12％"),
                         {"gpa_rank_pct": 9.1, "comprehensive_rank_pct": 12})
        self.assertNotIn("poverty_certified", extract_profile("是否通过困难认定"))
        self.assertFalse(extract_profile("困难认定未通过")["poverty_certified"])
        self.assertNotIn("gpa_rank_pct", extract_profile("排名前120%"))

    @patch("backend.service.store.save_decision", return_value=1)
    def test_all_entry_points(self, saved):
        args = {"question": "大二学生，能申请哪些奖学金？", "profile": SAMPLE}
        results = [decide(**args), service.api_decision(args), call_tool("evaluate_policy", args)]
        for d in results:
            self.assertEqual(d["eligible"], ["国家奖学金", "国家励志奖学金"])
            self.assertEqual(len(d["conflicts"]), 1)
            self.assertIn("不可同时获得", d["conflicts"][0]["message"])
            self.assertTrue(d["conflicts"][0]["source"])
            self.assertNotIn("毕业", d["answer"])
        self.assertNotIn("profile", results[2])
        self.assertEqual(saved.call_count, 1)

    def test_scopes(self):
        for q, count in [("国奖",1), ("励志奖学金",1), ("资助",4), ("奖助学金",3),
                         ("奖学金和贷款",3), ("转专业",1), ("国家奖学金和励志奖学金",2),
                         ("毕业资格",1), ("",6)]:
            d = decide(q, {})
            self.assertEqual(len(d["need_info"]), count, q)

    def test_explicit_all_and_invalid_values(self):
        self.assertEqual(len(decide("国奖", {}, keyword="全部项目")["need_info"]), 6)
        self.assertEqual(extract_profile("平均 999 分，综测前 0.001%，挂了999门"), {})

    def test_grants_and_transfer(self):
        self.assertEqual(decide("励志", dict(SAMPLE, discipline="有"))["blocked"], ["国家励志奖学金"])
        base = dict(SAMPLE, gpa=3, transfer_quota=True)
        self.assertEqual(decide("转专业", base)["need_info"], ["转专业资格"])
        for n, passed, status in [(1, True, "blocked"), (0, False, "blocked"), (0, True, "eligible")]:
            d = decide("转专业", dict(base, transfer_exam=passed, failed_courses=n))
            self.assertEqual(d[status], ["转专业资格"])
        self.assertIn("奖助体系总览", decide("奖学金", SAMPLE)["conflicts"][0]["source"])

    def test_amount_routing(self):
        from workflow import _aid_amounts
        self.assertEqual(_aid_amounts("国家奖学金一年多少钱？"), [])
        self.assertEqual(_aid_amounts("研究生助学贷款最高多少？"), [])
        self.assertEqual(_aid_amounts("贷款利率多少？"), [])
        self.assertIn("3700", _aid_amounts("国家助学金有几档？")[0]["amount"])
        self.assertIn("20000", _aid_amounts("生源地助学贷款最高多少？")[0]["amount"])

    def test_chat_summary_preserves_sources_and_details(self):
        from workflow import _decision_summary, node_message
        decision = decide("奖学金", SAMPLE)
        state = dict(branch="decision", answer=_decision_summary(decision),
                     sources=[{"doc": s, "section": "政策条文"} for s in decision["sources"]])
        node_message(state, None)
        self.assertIn("不可同时获得", state["final_text"])
        self.assertIn("出处", state["final_text"])
        self.assertLess(len(state["final_text"]), 600)
        self.assertTrue(all(p["materials"] for p in decision["details"]["eligible"]))

    def test_form_priority(self):
        d = decide("大二，成绩排名前1%，综测前8%，无违纪，无挂科，国奖", {"gpa_rank_pct": 11})
        self.assertEqual(d["blocked"], ["国家奖学金"])


class ToolTests(unittest.TestCase):
    def test_readonly_stdio_and_rpc(self):
        self.assertEqual(call_tool("plan_service", {"workflow":"jiaowuzhushou",
                         "question":"签证用在读证明"})["service"], "在读证明")
        listing = handle({"method":"tools/list","id":1}, readonly=True)["result"]
        self.assertEqual({t["name"] for t in listing["tools"]},
                         {"evaluate_policy","plan_service","search_knowledge"})
        for name in ("submit_repair_ticket", "query_ticket"):
            with self.assertRaises(ValueError):
                call_tool(name, {})
            self.assertIn("error",handle({"method":"tools/call","params":{"name":name}}, readonly=True))

    def test_ambiguous_and_wrong_department(self):
        def match(q):
            return plan_service({"question":q,"workflow":"jiaowuzhushou"})
        self.assertEqual(match("在读证明和成绩单")["status"], "clarify")
        self.assertEqual(match("奖学金")["status"], "guide")
        self.assertIn("身份证",match("出国要办在读证明")["checks"][-1])

    @patch("mcp_client.subprocess.run",side_effect=OSError())
    def test_tool_failure(self, run):
        with self.assertRaises(ToolUnavailable):
            call_tool("plan_service", {})
