"""验证云端分发包可在没有外部依赖的 stdio 客户端中使用。"""
import json
import subprocess
import sys
import unittest
from pathlib import Path


class PublicStdioTests(unittest.TestCase):
    def exchange(self, *messages):
        payload = b"".join((json.dumps(msg) + "\n").encode() for msg in messages)
        result = subprocess.run(
            [sys.executable, "-S", "-B", "-m", "campus_public.server"],
            cwd=Path(__file__).resolve().parents[2] / "agentarts/campus_mcp",
            input=payload, capture_output=True, check=True, timeout=10)
        self.assertEqual(result.stderr, b"")
        return [json.loads(line) for line in result.stdout.splitlines()]

    def test_protocol(self):
        for protocol in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"):
            replies = self.exchange(
                dict(jsonrpc="2.0", id=0, method="initialize", params={"protocolVersion": protocol}),
                dict(jsonrpc="2.0", method="notifications/initialized"),
                dict(jsonrpc="2.0", id="ping", method="ping"),
                dict(jsonrpc="2.0", id=2, method="tools/list"))
            self.assertEqual([r["id"] for r in replies], [0, "ping", 2])
            self.assertEqual(replies[0]["result"]["protocolVersion"], protocol)
            tools = replies[2]["result"]["tools"]
            self.assertEqual({t["name"] for t in tools}, {"campus_faq", "campus_aid", "campus_lab_entry"})
            self.assertTrue(all(t["annotations"]["readOnlyHint"] for t in tools))

    def test_read_only_and_current_standards(self):
        cases = [
            ("submit_repair_ticket", {}), ("campus_aid", {"project": "其他"}),
            ("campus_lab_entry", {"user": "test"}), ("campus_faq", {"question": 7}),
            ("campus_aid", {"project": "国家助学金"}),
            ("campus_faq", {"question": "国家助学金分几档，分别是多少钱"}),
            ("campus_faq", {"question": "国庆期间图书馆几点开门"}),
            ("campus_lab_entry", {}),
        ]
        replies = self.exchange(*(dict(jsonrpc="2.0", id=i, method="tools/call",
                                       params=dict(name=name, arguments=args))
                                  for i, (name, args) in enumerate(cases)))
        for reply in replies[:4]:
            self.assertEqual(reply["error"]["code"], -32602)
        values = [json.loads(r["result"]["content"][0]["text"]) for r in replies[4:]]
        for text in (values[0]["amount"], values[1]["answer"]):
            for key in ("每人每学期", "2350", "1850", "1400"):
                self.assertIn(key, text)
        self.assertFalse(values[2]["matched"])
        self.assertEqual(values[3]["url"], "https://lab.nebulark.me/")
