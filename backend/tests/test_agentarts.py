"""AgentArts 协议及问答链路回归。所有运行时响应均为离线样本。"""
import io
import json
import unittest
from unittest.mock import patch

import llm
from backend import service
from evaluation import EvalCase, ev_groundedness
from observability import Tracer
from policy_rules import load_policies
from knowledge_base import KnowledgeBase


def stream(*events):
    return "\n\n".join("data: " + json.dumps(event) for event in events) + "\n\ndata: [DONE]\n"


def response(body):
    resp = io.BytesIO(body.encode())
    resp.headers = {"Content-Type": "text/event-stream; charset=utf-8"}
    return resp


ANSWER = stream(
    {"event": "task_start", "data": {"text": "过程信息"}},
    {"event": "workflow_start", "data": {"workflow_name": "jiaowuzhushou"}},
    {"event": "message", "data": {"text": "一个"}},
    {"event": "message", "data": {"text": "工作日。"}},
    {"event": "node_end", "data": {"text": "内部数据"}},
)


class ScholarshipTest(unittest.TestCase):
    def test_annual_amounts_match_policy_and_guides(self):
        rules = {p["name"]: p for p in load_policies()["policies"]}
        kb = KnowledgeBase().build()
        for name, amount in (("国家奖学金", "10000"), ("国家励志奖学金", "6000")):
            with self.subTest(name=name):
                self.assertIn(amount, rules[name]["amount"])
                self.assertIn("财教〔2024〕181号", rules[name]["source"])
                question = f"{name}一年多少钱？"
                context = "\n".join(c.text for c in kb.search(question, 4, category="学工"))
                answer = llm.MockLLM().chat("", question, context)
                self.assertIn(f"本专科生{name}为每生每年 {amount} 元", answer)
                self.assertIn("财教〔2024〕181号", answer)


class TraceTest(unittest.TestCase):
    def test_same_millisecond_requests_get_distinct_traces(self):
        from datetime import datetime
        with patch("observability.datetime") as clock, patch("observability.time.time", return_value=1):
            clock.now.return_value = datetime(2026, 12, 14, 21, 8, 39, 122000)
            ids = {Tracer("图书馆几点开门？").trace_id for _ in range(100)}
        self.assertEqual(len(ids), 100)
        self.assertTrue(all(i.startswith("t-20261214-210839-122-") for i in ids))


class AgentArtsTest(unittest.TestCase):
    def setUp(self):
        runtime = llm.AgentArtsLLM("https://example.invalid", "campus", "test")
        self.enterContext(patch.object(llm, "_llm_instance", runtime))
        self.enterContext(patch.object(llm, "OPENAI_API_KEY", ""))
        self.enterContext(patch("workflow.LLM_MODE", "agentarts"))
        self.enterContext(patch("backend.store.save_trace"))
        self.enterContext(patch.object(service, "_ROUTER", None))
        self.http = self.enterContext(patch("urllib.request.urlopen", side_effect=lambda *a, **k: response(ANSWER)))

    def ask(self, question="在读证明多久能开出来？", user="student-a", conversation="one"):
        return service.api_chat({"question": question, "conversation_id": conversation, "no_ticket": True},
                                {"user_id": user, "role": "学生"})

    def test_campus_guide_sentences_are_from_the_published_section(self):
        cases = [
            ("按后勤办事指南，校内机动车限速为多少公里每小时？请注明出处。", "hq-03", "20 公里/小时"),
            ("学校快递驿站几点关门？", "hq-03", "20:00"),
            ("快递驿站能放多久", "hq-03", "3 天"),
            ("校内超市几点开门", "hq-03", "23:00"),
            ("第一食堂几点开门", "hq-03", "6:30"),
            ("补办期间临时校园卡有效期是多久？", "xk-05", "7 天"),
            ("临时卡押金多少", "xk-05", "20 元"),
            ("宿舍水电费有异议，几天内可以申请复核？", "xk-06", "5 个工作日"),
            ("校园网缴费后多久开通？", "xk-06", "10 分钟"),
            ("本科生一次能借几本书？", "ts-04", "10 册"),
            ("图书馆论文查收查引几天出结果？", "ts-06", "3 个工作日"),
            ("转专业第一学期绩点要求是多少？", "jw-06", "2.5"),
            ("三年制毕业审核什么时候启动？", "jw-06", "第 12 周"),
        ]
        for q, doc, fact in cases:
            with self.subTest(q=q):
                r = service.api_chat({"question": q, "mode": "auto", "no_ticket": True},
                                     {"user_id": "student", "role": "学生"})
                self.assertEqual(r["provider"], "faq")
                self.assertEqual(r["sources"][0]["doc_id"], doc)
                self.assertIn(fact, r["answer_body"])
                self.assertFalse(r["workflow"])
                self.assertFalse(r["mcp"])
        self.http.assert_not_called()

    def test_no_shortcut_for_uncertain_scope_or_modified_guide(self):
        from guide_answers import match
        kb = KnowledgeBase().build()
        for q in ["非机动车限速多少", "校外机动车限速多少", "国庆食堂几点开门",
                  "校内机动车限速多少，骑车呢", "校内机动车限速多少？食堂几点开门？",
                  "按图书馆服务指南，校内机动车限速多少", "我绩点2.3能不能转专业？"]:
            self.assertIsNone(match(q, kb), q)
        q = "校内机动车限速多少"
        self.assertIsNone(match(q, KnowledgeBase()))
        from dataclasses import replace
        row = next(c for c in kb.chunks if "校园内机动车限速" in c.text)
        kb.chunks.append(replace(row, text=row.text.replace("20 公里", "15 公里")))
        self.assertIsNone(match(q, kb))

    def test_lookup_keeps_actual_cloud_route_and_local_action_separate(self):
        self.http.side_effect = lambda *a, **k: response(stream(
            {"event": "workflow_start", "data": {"workflow_name": "xiaoyuanzhinansucha"}},
            {"event": "message", "data": {"text": "请立即挂失。出处：《校园卡服务指南》"}}))
        r = self.ask("校园卡丢了怎么挂失？")
        self.assertEqual(r["workflow"], "xiaoyuanzhinansucha")
        self.assertEqual(r["provider"], "agentarts")
        self.assertEqual(r["mcp"]["plan"]["service"], "校园卡补办")
        self.assertEqual(r["tools"], ["mcp:plan_service"])
        self.assertFalse(r.get("ticket"))

    def test_logistics_detail_directs_cloud_without_supplying_answer(self):
        q = "校内机动车限速多少？"
        self.http.side_effect = lambda *a, **k: response(stream(
            {"event": "workflow_start", "data": {"workflow_name": "houqinzhushou"}},
            {"event": "message", "data": {"text": "限速为20公里/小时。出处：《后勤办事指南》"}}))
        r = self.ask(q)
        query = json.loads(self.http.call_args.args[0].data)["inputs"]["query"]
        self.assertIn(q, query)
        self.assertIn("后勤助手", query)
        self.assertIn("校园交通", query)
        self.assertNotIn("20", query)
        self.assertEqual(r["provider"], "agentarts")
        self.assertEqual(r["workflow"], "houqinzhushou")
        self.assertFalse(r["degraded"])

    def test_miss_and_connection_failure_are_not_counted_as_cloud_answers(self):
        self.http.side_effect = [response(stream(
            {"event": "message", "data": {"text": "资料中未提及这个问题。"}})), TimeoutError()]
        for _ in range(2):
            r = self.ask("校园内机动车限速是多少？")
            self.assertTrue(r["degraded"])
            self.assertEqual(r["provider"], "extract")
            self.assertIn("20 公里/小时", r["answer_body"])
            self.assertIn("后勤办事指南", r["answer"])
            self.assertFalse(r["workflow"])
        self.assertEqual(self.http.call_count, 2)

    def test_aid_amounts_use_rules_with_sources(self):
        for question, amount in [("国家助学金分几档？", "3700"), ("生源地助学贷款最高能贷多少钱？", "20000")]:
            result = self.ask(question)
            self.assertEqual(result["provider"], "policy")
            self.assertIn(amount, result["answer"])
            self.assertIn("财教", result["sources"][0]["section"])
            self.assertFalse(result.get("workflow"))
        self.http.assert_not_called()

    def test_college_grant_is_per_semester_not_per_year(self):
        for q in ("国家贫困生助学金有几档？", "一般困难每学期助学金能拿多少？",
                  "本校专科特困助学金每学期发多少钱？"):
            result = self.ask(q)
            self.assertEqual(result["provider"], "policy")
            school, national = result["answer"].split("全国参考：", 1)
            for term in ("本校", "每人每学期", "学生提供", "特困 2350 元", "困难 1850 元",
                         "一般困难 1400 元", "学校当学期通知"):
                self.assertIn(term, school)
            self.assertNotIn("3700", school)
            self.assertIn("每人每年平均 3700 元", national)
        self.http.assert_not_called()

    def test_cloud_route_and_sources(self):
        result = self.ask()
        self.assertEqual(result["provider"], "agentarts")
        self.assertEqual(result["workflow"], "jiaowuzhushou")
        self.assertEqual(result["agent"], "教务助手")
        self.assertEqual(result["answer"], "一个工作日。")
        self.assertEqual(result["sources"], [])
        self.assertEqual(result["context"], "")
        self.assertFalse(result["degraded"])
        self.assertEqual(json.loads(self.http.call_args.args[0].data), {"inputs": {"query": "在读证明多久能开出来？"}})

    def test_fast_answers_are_exact_and_never_claim_cloud_routing(self):
        user = {"user_id": "student", "role": "学生"}
        def ask(q, mode="auto"):
            return service.api_chat({"mode": mode, "question": q, "no_ticket": True}, user)
        answer = ask("请问，在读证明多久能开出来？")
        self.assertEqual(answer["provider"], "faq")
        self.assertEqual(answer["workflow"], "")
        self.assertEqual(answer["sources"][0]["doc_id"], "jw-01")
        self.assertIn("1 个工作日", answer["answer"])
        self.assertEqual(answer["mcp"]["plan"]["service"], "在读证明")
        self.assertEqual(answer["feedback"]["cohort"], "demo")
        self.http.assert_not_called()
        for q, mode in [("在读证明多久能开出来？", "detail"), ("国庆当天图书馆几点开门？", "auto"),
                        ("图书馆几点开门，能借几本书？", "auto")]:
            self.assertEqual(ask(q, mode)["provider"], "agentarts")
        self.assertEqual(self.http.call_count, 3)

    def test_runtime_to_readonly_tool(self):
        result = self.ask()
        self.assertIn("mcp:plan_service", result["tools"])
        self.assertEqual(result["mcp"]["plan"]["service"], "在读证明")
        self.assertEqual(result["sources"], [])

    def test_mcp_downtime_preserves_cloud_reply(self):
        from mcp_client import ToolUnavailable
        with patch("workflow.call_mcp", side_effect=ToolUnavailable):
            result = self.ask()
        self.assertEqual(result["answer"], "一个工作日。")
        self.assertEqual(result["mcp"]["status"], "unavailable")
        self.assertNotIn("mcp:plan_service", result["tools"])

    def test_isolated_sessions_and_followups(self):
        self.ask()
        self.ask("那呢？")
        self.ask(user="student-b")
        self.ask(conversation="two")
        self.ask(conversation="")
        self.ask(conversation="")
        sessions = [c.args[0].get_header("X-hw-agentarts-session-id") for c in self.http.call_args_list]
        self.assertEqual(len(sessions), 6)
        self.assertEqual(sessions[0], sessions[1])
        self.assertEqual(len(set(sessions)), 5)
        self.assertNotIn("student-a", sessions[0])

    def test_no_content_or_error_does_not_expose_events(self):
        for data in (stream({"event": "task_start", "data": {"text": "内部数据"}}),
                     stream({"event": "message", "data": {"text": "未完成"}}, {"event": "error"}),
                     "data: {broken", '{"error_code":"bad","message":"内部错误"}', '{"id":"id"}'):
            with self.subTest(data=data), self.assertRaises(RuntimeError):
                llm._parse_agentarts(data, "application/json")

    def test_simple_json_and_named_events(self):
        self.assertEqual(llm._parse_agentarts('{"outputs":{"answer":"完成"}}', "application/json"), ("完成", ""))
        self.assertEqual(llm._parse_agentarts('event: message\ndata: {"text":"答复"}\n\n', "text/event-stream"),
                         ("答复", ""))

    def test_offline_extraction_and_no_match(self):
        self.http.side_effect = TimeoutError()
        result = self.ask()
        self.assertTrue(result["degraded"])
        self.assertEqual(result["provider"], "extract")
        self.assertTrue(result["sources"])
        self.assertIn("工作日", result["answer"])
        miss = self.ask("xyzxyzxyz")
        self.assertTrue(miss["degraded"])
        self.assertEqual(miss["branch"], "fallback")
        self.assertEqual(miss["sources"], [])

    def test_offline_faq_does_not_repeat_opening_hours(self):
        self.http.side_effect = TimeoutError()
        result = self.ask("图书馆几点开门？")
        self.assertEqual(result["answer_body"].count("22:00"), 1)
        self.assertNotIn("参考依据", result["answer_body"])
        self.assertTrue(result["sources"])

    def test_local_cross_check_does_not_become_platform_citation(self):
        case = EvalCase("test", "正向", "在读证明多久能开出来？")
        result = service.get_router().answer(case.question, repair={})
        result["answer"] = "1 个工作日"
        self.assertTrue(ev_groundedness(case, result)[0])
        result["answer"] = "99999 个工作日"
        self.assertFalse(ev_groundedness(case, result)[0])
        self.assertEqual(result["sources"], [])
        self.assertNotIn("verification_context", self.ask())

    def test_backup_model(self):
        self.http.side_effect = lambda *a, **k: response(stream({"event": "task_start"}))
        with patch.object(llm, "OPENAI_API_KEY", "fake"), patch.object(llm.OpenAICompatLLM, "chat", return_value="备用答复"):
            result = self.ask()
        self.assertEqual(result["provider"], "model")
        self.assertTrue(result["degraded"])
        self.assertIn("备用答复", result["answer"])
        self.assertTrue(result["sources"])

    def test_local_actions_never_invoke_runtime(self):
        self.assertEqual(self.ask("帮我伪造材料")["branch"], "blocked")
        self.assertEqual(self.ask("3号宿舍楼502水管漏水，帮我报修")["branch"], "guide_repair")
        self.http.assert_not_called()
