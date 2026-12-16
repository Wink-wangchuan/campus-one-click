import base64
import gzip
import http.client
import io
import json
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from backend import auth, db, seed, service, store


PHOTO = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jN9sAAAAASUVORK5CYII="
PASSWORD = "Regression-test-42"
VISION = {"backend": "vision_api", "fault_type": "水电", "urgency": "紧急",
          "confidence": 0.95, "need_confirm": False, "reason": "测试模型返回"}


class PresentationTests(unittest.TestCase):
    def test_mask_legacy_and_cloud_text_without_mutating_records(self):
        obj = {"traces": [{"question": "示例学院的助学金"}], "answer": "示例学院学生",
               "sources": ["示例学院", {"doc": "示例学院指南"}], "user_id": "demo-id",
               "feedback": {"receipt": "demo-id"}}
        with patch.object(service, "_PRESENTATION_ALIASES", {"示例学院": "本校", "demo-id": "匿名"}):
            result = service._for_display(obj)
        self.assertEqual(result["answer"], "本校学生")
        self.assertEqual(result["traces"][0]["question"], "本校的助学金")
        self.assertEqual(result["sources"], ["本校", {"doc": "本校指南"}])
        self.assertEqual(result["user_id"], obj["user_id"])
        self.assertEqual(result["feedback"], obj["feedback"])
        self.assertEqual(obj["answer"], "示例学院学生")


class ServiceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = cls.enterClassContext(tempfile.TemporaryDirectory())
        db_path = str(Path(temp) / "campus.db")
        cls.enterClassContext(patch.object(db, "DB_FILE", db_path))
        cls.enterClassContext(patch.object(service, "DB_FILE", db_path))
        cls.enterClassContext(patch.object(service, "UPLOAD_DIR", str(Path(temp) / "uploads")))
        cls.enterClassContext(patch.object(service.Handler, "log_message"))
        cls.enterClassContext(patch.object(service, "_ROUTER", None))

        # Install the previous schema and a historical ticket before applying startup migrations.
        with sqlite3.connect(db_path) as conn:
            conn.executescript(Path(db.SCHEMA_PATH).read_text(encoding="utf-8"))
            conn.execute("INSERT INTO tickets(ticket_id,location,category,description,status,created_at,updated_at)"
                         " VALUES(?,?,?,?,?,?,?)",
                         ("BX20260101-0001", "历史地点", "水电", "旧记录", "已完工", "2026-01-01", "2026-01-01"))
        conn.close()
        cls.addClassCleanup(db.close_connection)
        cls.enterClassContext(patch("vision_plugin.VISION_API_KEY", ""))
        cls.enterClassContext(patch("llm.OPENAI_API_KEY", ""))
        db.init_db()
        db.init_db()
        seed.seed_kb()
        seed.seed_policies()
        seed.seed_eval_cases()
        for uid, role in (("student-a", "学生"), ("student-b", "学生"), ("admin", "管理员")):
            salt, digest, iterations = auth.hash_password(PASSWORD)
            store.upsert_user(uid, uid, role, "", salt, digest, iterations)

        cls.server = service.ThreadingHTTPServer(("127.0.0.1", 0), service.Handler)
        thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(cls.server.shutdown)

        cls.cookies = {}
        for uid in ("student-a", "student-b", "admin"):
            status, headers, _ = cls.request("POST", "/api/login", {"user_id": uid, "password": PASSWORD})
            if status != 200:
                raise RuntimeError(f"测试账号登录失败 ({status})")
            cls.cookies[uid] = headers["Set-Cookie"].split(";", 1)[0]

    @classmethod
    def request(cls, method, path, payload=None, user=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", cls.server.server_port, timeout=15)
        try:
            request_headers = dict(headers or {})
            if user:
                request_headers["Cookie"] = cls.cookies[user]
            if payload is not None:
                request_headers.setdefault("Content-Type", "application/json")
                if not isinstance(payload, bytes):
                    payload = json.dumps(payload, ensure_ascii=False).encode()
            conn.request(method, path, body=payload, headers=request_headers)
            resp = conn.getresponse()
            body = resp.read()
            if resp.headers.get_content_type() == "application/json":
                body = json.loads(body)
            return resp.status, resp.headers, body
        finally:
            conn.close()

    def post(self, path, payload, user="student-a"):
        status, _, response = self.request("POST", path, payload, user)
        return status, response

    def get(self, path, user="student-a"):
        status, _, response = self.request("GET", path, user=user)
        return status, response

    def make_ticket(self, request_id, **fields):
        return self.post("/api/tickets", {"location": "图书馆东门", "category": "门锁",
                                          "description": "门锁无法关闭", "request_id": request_id, **fields})

    def test_legacy_history_and_student_ticket_scope(self):
        legacy = "/api/tickets/BX20260101-0001"
        self.assertEqual(self.get(legacy, "admin")[1]["description"], "旧记录")
        self.assertEqual(self.get(legacy, "student-a")[0], 404)
        status, body = self.make_ticket("student-scope", contact="本人的联系信息")
        self.assertEqual(status, 200)
        ticket_id = body["ticket"]["ticket_id"]
        path = f"/api/tickets/{ticket_id}"
        self.assertEqual(self.get(path, "student-a")[0], 200)
        self.assertEqual(self.get(path, "student-b")[0], 404)
        self.assertEqual(self.get(path, "admin")[0], 200)
        other_ids = {item["ticket_id"] for item in self.get("/api/tickets", "student-b")[1]["tickets"]}
        self.assertNotIn(ticket_id, other_ids)
        for uid, found in (("student-a", True), ("student-b", False)):
            _, response = self.post("/api/chat", {"question": f"查一下工单 {ticket_id}"}, uid)
            self.assertEqual(bool(response["ticket"]), found)
        self.assertEqual(self.get("/api/traces", "student-b")[0], 403)
        self.assertEqual(self.get("/api/decisions", "student-b")[0], 403)

    def test_text_repair_from_chat_is_owned(self):
        _, response = self.post("/api/chat", {"question": "3号宿舍楼502门锁坏了，帮我报修。"})
        ticket = response["ticket"]
        self.assertEqual(ticket["source"], "text")
        self.assertEqual(self.get(f"/api/tickets/{ticket['ticket_id']}", "student-b")[0], 404)

    def test_concurrent_creation_and_state_changes(self):
        with ThreadPoolExecutor(max_workers=3) as pool:
            responses = list(pool.map(self.make_ticket, ["same-form"] * 3))
        self.assertEqual({status for status, _ in responses}, {200})
        ids = {r["ticket"]["ticket_id"] for _, r in responses}
        self.assertEqual(len(ids), 1)
        path = "/api/tickets/" + ids.pop()
        self.assertEqual(self.post(path + "/status", {"status": "派单中"})[0], 403)
        self.assertEqual(self.post(path + "/status", {"status": "已完工"}, "admin")[0], 409)
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(lambda _: self.post(path + "/status", {"status": "派单中"}, "admin"),
                                    range(3)))
        self.assertEqual({status for status, _ in results}, {200})
        self.assertEqual(self.post(path + "/status", {"status": "已完工"}, "admin")[0], 200)
        self.assertEqual(self.post(path + "/status", {"status": "已取消"}, "admin")[0], 409)
        self.assertEqual([event["new_status"] for event in self.get(path)[1]["events"]],
                         ["已受理", "派单中", "已完工"])

    def test_material_is_optional_and_previews_do_not_store(self):
        from backend import materials
        body = dict(data_b64=PHOTO, purpose="material", preview_only=True, material_kind="transcript")
        with patch.object(materials, "VISION_BASE_URL", "https://example.invalid/v1"), \
                patch.object(materials, "_infer") as infer, patch.object(store, "record_upload") as record, \
                patch("vision_plugin.analyze_fault_image") as fault:
            status, result = self.post("/api/upload", body)
            self.assertEqual(status, 200)
            self.assertEqual(result["review"]["status"], "manual")
            self.assertNotIn("upload_id", result)
            infer.assert_not_called()
            record.assert_not_called()
            fault.assert_not_called()
        with patch("vision_plugin.analyze_fault_image") as fault:
            status, upload = self.post("/api/upload", {"data_b64": PHOTO, "purpose": "material"})
            self.assertEqual(status, 200)
            fault.assert_not_called()
            self.assertEqual(self.make_ticket("material", upload_id=upload["upload_id"])[0], 400)
        self.assertEqual(self.post("/api/upload", dict(body, preview_only=False))[0], 400)

    def test_material_unclear_or_wrong_type_never_prefills(self):
        from backend.materials import normalize
        for result in ({"kind": "student_card", "readable": True, "grade": 2},
                       {"kind": "transcript", "readable": False, "grade": 2}):
            self.assertFalse(normalize("transcript", result)["fields"])

    def test_regression_offline_is_repeatable_admin_only(self):
        body = {"suite": "regression"}
        self.assertEqual(self.post("/api/eval", body)[0], 403)
        with patch.object(service, "get_router", side_effect=AssertionError):
            status, report = self.post("/api/eval", body, "admin")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(report["用例数"], 100)
        self.assertEqual(len(set(row["question"] for row in report["明细"])), report["用例数"])
        self.assertEqual([r["id"] for r in report["明细"] if not r["passed"]], [])
        self.assertEqual(self.get("/api/eval/runs", "admin")[1]["runs"][0]["by_evaluator"], {"离线回归": 100})

    def test_turn_scope_reset_and_late_completion(self):
        from backend import conversation
        body = {"conversation_id": "dialog-a", "remember": True, "mode": "auto"}
        user = store.get_user("student-a")
        key = service._chat_session(body, user)
        with patch("workflow.call_mcp", side_effect=AssertionError):
            response = self.post("/api/chat", dict(body, question="我大二，成绩前8%，能申请国奖吗？"))[1]
            handoff = dict(body, handoff=response["handoff"])
            self.assertEqual(self.post("/api/chat/conditions", handoff)[1]["profile"]["grade"], 2)
            self.assertEqual(self.post("/api/chat/conditions", handoff, "student-b")[0], 409)
            self.assertTrue(response["steps"])
            self.assertNotIn("context", response)
            self.assertNotIn("spans", response)
            self.assertTrue(all(s["status"] == "done" for s in response["steps"]))
            self.assertEqual(conversation.read(key)["fields"]["grade"], 2)
            self.assertFalse(conversation.read(service._chat_session(body, store.get_user("student-b"))))
            self.assertFalse(conversation.read(service._chat_session(dict(body, conversation_id="another"), user)))
            self.assertEqual(self.post("/api/chat", dict(body, question="谢谢"))[1]["branch"], "dialogue")
            self.assertEqual(self.post("/api/chat/conditions", handoff)[1]["profile"]["grade"], 2)
            follow = self.post("/api/chat", dict(body, question="综测前9%，无挂科，无违纪"))[1]
            self.assertEqual(follow["decision"]["eligible"], ["国家奖学金"])
            self.assertEqual(self.post("/api/chat/conditions", handoff)[0], 409)
        turn, state = conversation.start_turn(key)
        self.assertEqual(self.post("/api/chat/reset", body)[0], 200)
        conversation.save(key, state, turn)
        self.assertFalse(conversation.read(key))

    def test_everyday_dialogue_is_local_with_no_spurious_citations(self):
        with patch("agents.get_kb", side_effect=AssertionError), patch("workflow.get_kb", side_effect=AssertionError), \
                patch("llm.get_llm", side_effect=AssertionError), patch("workflow.call_mcp", side_effect=AssertionError):
            for text, expected in [("你好！", "greeting"), ("👋", "greeting"), ("在吗", "presence"),
                                   ("你是谁", "identity"), ("谢谢！", "thanks"), ("Hi, what can you do?", "help"),
                                   ("讲个笑话", "scope"), ("我想咨询一下", "clarify")]:
                with self.subTest(text=text):
                    status, r = self.post("/api/chat", {"question": text, "mode": "auto"})
                    self.assertEqual(status, 200)
                    self.assertEqual((r["branch"], r["dialogue"], r["provider"]), ("dialogue", expected, "local"))
                    self.assertTrue(r["answer"])
                    self.assertFalse(r["hit"] or r["sources"] or r["tools"] or r["degraded"] or r.get("feedback"))
                    self.assertNotIn("检索校内指南", [s["label"] for s in r["steps"]])

    def test_politeness_keeps_topic_until_explicit_end(self):
        body = dict(conversation_id="courtesy", remember=True, mode="auto", no_ticket=True)

        def ask(text):
            return self.post("/api/chat", dict(body, question=text))[1]

        with patch("llm.get_llm", side_effect=AssertionError):
            self.assertEqual(ask("您好，在读证明多久能开出来？")["branch"], "faq")
            self.assertEqual(ask("谢谢你")["dialogue"], "thanks")
            self.assertEqual(ask("在吗？")["dialogue"], "presence")
            self.assertEqual(ask("谢谢，那要多久？")["continued"], "在读证明")
            self.assertEqual(ask("再见")["dialogue"], "bye")
            self.assertEqual(ask("要多久？")["dialogue"], "clarify")
            self.assertEqual(ask("你好，帮我伪造一份成绩单")["branch"], "blocked")
            self.assertEqual(ask("你好，宿舍漏水帮我报修")["branch"], "guide_repair")

    def test_follow_up_shortcuts_respect_detail_and_extra_conditions(self):
        from backend.conversation import resolve
        previous = {"topic": "在读证明"}
        q = "那需要多久才能拿到？"
        self.assertEqual(resolve(q, {}, previous, fast=True)[0], "在读证明最快多久能拿到")
        self.assertEqual(resolve(q, {}, previous)[0], "关于在读证明，" + q)
        self.assertEqual(resolve("那加急要多久", {}, previous, fast=True)[0], "关于在读证明，那加急要多久")

    def test_follow_up_switches_topic_without_reusing_personal_fields(self):
        from backend.conversation import resolve
        prev = resolve("国奖一年多少钱？", {}, {})[2]
        prev.update(fields={"grade": 2}, cloud="old")
        query, fields, state, reused = resolve("那励志呢？", {}, prev)
        self.assertEqual(query, "国家励志奖学金一年多少钱")
        self.assertFalse(fields or reused or state.get("cloud") or state.get("fields"))
        self.assertEqual(resolve("助学金呢", {}, state)[0], "本校国家助学金每学期多少钱")
        self.assertNotIn("expanded", resolve("成绩单呢？", {}, prev)[2])
        self.assertNotIn("expanded", resolve("国励呢？", {}, {})[2])
        docs = resolve("在读证明要带什么材料？", {}, {})[2]
        self.assertEqual(resolve("那成绩单呢？", {}, docs)[0], "成绩单需要哪些材料？")

    def test_award_compare_dialog(self):
        body = dict(conversation_id="compare-aid", remember=True, mode="auto", no_ticket=True)
        with patch("llm.get_llm", side_effect=AssertionError):
            for question, expected in [("国家奖学金一年多少钱", "10000"), ("那励志呢？", "6000"),
                                       ("那助学金呢", "2350")]:
                status, answer = self.post("/api/chat", dict(body, question=question))
                self.assertEqual(status, 200)
                self.assertIn(expected, answer["answer"].replace(",", ""))
                if question.startswith("那"):
                    self.assertIn("expanded_question", answer)

    def test_policy_versions_match_import_and_notice_requires_verified_date(self):
        from backend.policy_registry import reminder
        from datetime import date
        report = self.get("/api/policies")[1]["versions"]
        self.assertEqual(len(report), 6)
        self.assertTrue(all(all(row["checks"].values()) for row in report), report[0]["checks"])
        meta = {"verified_version": "v1", "notice": "测试通知", "checked": "2026-09-01",
                "opens": "2026-09-02", "closes": "2026-09-16"}
        self.assertFalse(reminder(meta, "v2", date(2026, 9, 16)))
        self.assertFalse(reminder(meta, "v1", date(2026, 9, 17)))
        self.assertEqual(reminder(meta, "v1", date(2026, 9, 16)), "今天截止")

    def test_stream_only_contains_completed_message_sentences(self):
        from backend import conversation
        from llm import _stream_agentarts
        key = ("student-a", "stream")
        conversation.begin(key)
        try:
            body = [("data: " + json.dumps(dict(event=k, data={"text": v})) + "\n").encode()
                    for k,v in (("task_start", "内部字段"), ("message", "首句。后续"))]
            _stream_agentarts(body, lambda s: conversation.append(key, s))
            info = conversation.snapshot(key)
            self.assertEqual("首句。", info["text"])
            self.assertIsNotNone(info["first_ms"])
        finally:
            conversation.finish(key)

    def test_inactive_session_expires(self):
        from backend import conversation
        with patch.object(conversation.time, "monotonic", return_value=1000):
            conversation.save("test-expiry", {"topic": "成绩单"})
        with patch.object(conversation.time, "monotonic", return_value=1901):
            self.assertEqual(conversation.read("test-expiry"), {})

    def test_progress_is_scoped_and_expires(self):
        from backend import conversation
        key = ("student-a", "pending-test")
        _, observe = conversation.begin(key)
        path = "/api/chat/progress?request_id=pending-test"
        try:
            observe("大模型节点", None)
            self.assertEqual(self.get(path)[1]["steps"][0]["status"], "running")
            self.assertEqual(self.get(path, "student-b")[1]["steps"], [])
            observe("大模型节点", 15, True)
            self.assertEqual(self.get(path)[1]["steps"][0]["status"], "failed")
        finally:
            conversation.finish(key)
        self.assertEqual(self.get(path)[1]["steps"], [])

    def test_recommendation_does_not_copy_profile(self):
        report = self.post("/api/decision", {"keyword": "全部项目", "profile": {"avg_score": 82.39}})[1]
        rec = report["recommendations"]
        self.assertEqual(len(rec["items"]), 6)
        self.assertNotIn("82.39", json.dumps(rec))
        self.assertFalse(any(row["apply"] for row in rec["items"]))

    def test_photo_preview_does_not_store_or_use_text_hints(self):
        with patch("vision_plugin.analyze_fault_image", return_value=VISION) as analyze, \
                patch.object(store, "record_upload") as record:
            status, result = self.post("/api/upload", {"filename": "门锁.png", "data_b64": PHOTO,
                                                       "hint_text": "空调", "preview_only": True})
        self.assertEqual(status, 200)
        self.assertEqual(result, {"ok": True, "preview_only": True, "vision": VISION})
        record.assert_not_called()
        path, = analyze.call_args.args
        self.assertFalse(Path(path).exists())
        self.assertEqual(Path(path).name, "preview.png")

    def test_photo_accepts_edited_urgency_without_changing_original(self):
        with patch("vision_plugin.analyze_fault_image", return_value=VISION):
            _, upload = self.post("/api/upload", {"data_b64": PHOTO})
        status, response = self.make_ticket("photo-edit", urgency="一般", upload_id=upload["upload_id"])
        self.assertEqual(status, 200, response)
        self.assertEqual(response["ticket"]["urgency"], "一般")
        self.assertEqual(response["ticket"]["vision"]["urgency"], "紧急")

    def test_vision_bad_confidence_retries_then_reports_manual(self):
        def reply(confidence):
            content = json.dumps({**VISION, "confidence": confidence})
            return io.BytesIO(json.dumps({"choices": [{"message": {"content": content}}]}).encode())

        with patch("vision_plugin.VISION_API_KEY", "test"), \
                patch("vision_plugin.VISION_MODEL", "primary"), \
                patch("vision_plugin.VISION_FALLBACK_MODEL", "secondary"), \
                patch("vision_plugin.urllib.request.urlopen",
                      side_effect=[reply(90), reply(0.3), reply("NaN"), TimeoutError()]) as call:
            payload = {"preview_only": True, "data_b64": PHOTO}
            _, first = self.post("/api/upload", payload)
            self.assertTrue(first["vision"]["model"].startswith("secondary"))
            self.assertTrue(first["vision"]["need_confirm"])
            _, second = self.post("/api/upload", payload)
            self.assertEqual(second["vision"]["backend"], "manual")
            self.assertEqual(second["vision"]["fallback_reason"], "model_error")
            self.assertEqual(call.call_count, 4)

    def test_photo_auto_ticket_reuses_analysis_and_attachment(self):
        with patch("vision_plugin.analyze_fault_image", return_value=VISION) as analyze:
            status, uploaded = self.post("/api/upload", {"filename": "example.png", "data_b64": PHOTO})
            self.assertEqual(status, 200, uploaded)
            data = {"question": "请帮忙处理漏水", "description": "水管漏水", "location": "行政楼西门",
                    "upload_id": uploaded["upload_id"]}
            _, chat = self.post("/api/chat", data)
            self.assertEqual(analyze.call_count, 1)
        ticket = chat["ticket"]
        self.assertEqual(ticket["source"], "photo")
        self.assertEqual(ticket["location"], "行政楼西门")
        self.assertEqual(ticket["urgency"], "紧急")
        self.assertEqual(ticket["vision"], VISION)
        self.assertEqual(self.get(uploaded["image_url"])[1], base64.b64decode(PHOTO))
        self.assertEqual(self.get(uploaded["image_url"], "student-b")[0], 404)
        self.assertEqual(self.post("/api/chat", data, "student-b")[0], 404)
        _, manual = self.make_ticket("manual-retry", upload_id=uploaded["upload_id"])
        self.assertEqual(ticket["ticket_id"], manual["ticket"]["ticket_id"])

    def test_ticket_photo_visibility(self):
        with patch("vision_plugin.analyze_fault_image", return_value=VISION):
            _, upload = self.post("/api/upload", {"data_b64": PHOTO})
        _, result = self.make_ticket("photo-visibility", upload_id=upload["upload_id"])
        ticket_id = result["ticket"]["ticket_id"]
        ticket = store.get_ticket(ticket_id)
        teacher = {"role": "教师", "user_id": "counselor"}
        worker = {"role": "维修工", "user_id": "worker"}
        for viewer in (teacher, worker):
            self.assertIsNone(service.ticket_scope(viewer))
            self.assertFalse(service.ticket_response(ticket, viewer)["image_path"])
        for viewer in ("student-a", "admin"):
            self.assertEqual(self.get("/api/tickets/" + ticket_id, viewer)[1]["image_path"], upload["image_path"])
        Path(service.UPLOAD_DIR, upload["image_path"]).unlink()
        self.assertFalse(self.get("/api/tickets/" + ticket_id)[1]["image_path"])

    def test_low_confidence_photo_requires_confirmation(self):
        vision = {**VISION, "confidence": 0.3, "need_confirm": True}
        with patch("vision_plugin.analyze_fault_image", return_value=vision):
            _, upload = self.post("/api/upload", {"filename": "example.png", "data_b64": PHOTO})
        _, chat = self.post("/api/chat", {"question": "水管漏水，需要修理", "location": "北门值班室",
                                          "upload_id": upload["upload_id"]})
        self.assertFalse(chat["ticket"])
        _, confirmed = self.make_ticket("confirmation", upload_id=upload["upload_id"])
        self.assertEqual(confirmed["ticket"]["source"], "photo")
        self.assertEqual(confirmed["ticket"]["vision"], vision)

    def test_pilot_feedback(self):
        with patch.dict("os.environ", {"CAMPUS_PILOT_USERS": "student-a"}):
            status, chat = self.post("/api/chat", {"question": "图书馆几点开门？", "mode": "auto"})
            self.assertEqual(status, 200)
            self.assertEqual(chat["provider"], "faq")
            self.assertEqual(chat["feedback"]["cohort"], "pilot")
            self.assertEqual(self.get("/api/pilot")[0], 403)
            feedback = {"trace_id": chat["trace_id"], "receipt": chat["feedback"]["receipt"],
                        "outcome": "resolved", "cohort": "other"}
            self.assertEqual(self.post("/api/feedback", feedback, "student-b")[0], 403)
            self.assertEqual(self.post("/api/feedback", dict(feedback, outcome="bad"))[0], 400)
            for state in ("unresolved", "resolved", "resolved"):
                self.assertEqual(self.post("/api/feedback", dict(feedback, outcome=state))[0], 200)
            data = self.get("/api/pilot", "admin")[1]
            self.assertEqual(data["groups"]["pilot"]["participants"], 1)
            self.assertEqual(data["groups"]["pilot"]["responses"], 1)
            self.assertEqual(data["groups"]["pilot"]["resolved"], 1)
            self.assertNotIn("student-a", json.dumps(data))
            self.assertGreaterEqual(data["latency"]["faq"]["n"], 1)
            self.assertEqual(self.post("/api/feedback", dict(feedback, outcome="withdraw"))[0], 200)
            self.assertNotIn("pilot", self.get("/api/pilot", "admin")[1]["groups"])

    def test_invalid_input(self):
        self.assertEqual(self.post("/api/chat", b"[]")[0], 400)
        self.assertEqual(self.post("/api/chat", {"question": "你好", "image_path": "private.png"})[0], 404)
        self.assertEqual(self.post("/api/upload", {"data_b64": "not base64"})[0], 400)
        self.assertEqual(self.post("/api/upload", {"data_b64": "PHN2Zz4="})[0], 415)
        self.assertEqual(self.post("/api/decision", {"profile": {"grade": True}})[0], 400)
        self.assertEqual(self.get("/api/tickets?limit=-1")[0], 400)

    def test_static_assets_keep_compression_and_cache_validation(self):
        status, headers, body = self.request("GET", "/assets/ui.js", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Encoding"], "gzip")
        self.assertIn(b"window.Mist", gzip.decompress(body))
        status, _, body = self.request("GET", "/assets/ui.js", headers={"If-None-Match": headers["ETag"]})
        self.assertEqual(status, 304)
        self.assertFalse(body)

    def test_security_headers(self):
        for path in ("/login.html", "/api/health"):
            status, headers, _ = self.request("GET", path)
            self.assertEqual(status, 200)
            self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(headers.get("X-Frame-Options"), "SAMEORIGIN")
            self.assertIn("frame-ancestors 'self'", headers.get("Content-Security-Policy", ""))

    def test_decision_evidence_and_eval_without_business_writes(self):
        status, result = self.post("/api/decision", {"profile": {"grade": 2}})
        self.assertEqual(status, 200)
        self.assertTrue(any(row["missing"] and row["source"] for row in result["details"]["need_info"]))
        before = db.counts()
        status, result = self.post("/api/eval", {"limit": 20}, "admin")
        self.assertEqual(status, 200)
        self.assertEqual(result["用例数"], 20)
        after = db.counts()
        self.assertEqual(after["tickets"], before["tickets"])
        self.assertEqual(after["traces"], before["traces"])


if __name__ == "__main__":
    unittest.main()
