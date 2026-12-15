"""验证云端代码节点与实际只读 MCP 实现之间的字段和行为约定。"""

import json
import unittest

from agentarts.campus_mcp.campus_public.server import call
from agentarts.native.result import main as render
from agentarts.native.route import main as route


class NativeMcpTests(unittest.TestCase):
    def test_public_queries(self):
        questions = (
            ("我想预约机房", "lab", "https://lab.nebulark.me/"),
            ("请问，实验室机房怎么预约？", "lab", "尚未创建预约"),
            ("图书馆几点开门？", "faq", "ts-04"),
            ("专科国家助学金每学期分几档，分别多少钱？", "aid", "特困 2350 元"),
            ("国家励志奖学金多少钱？", "aid", "6000 元"),
            ("本专科生国家奖学金一年多少钱", "aid", "10000 元"),
            ("生源地信用助学贷款最高额度", "aid", "20000 元"),
        )
        for query, expected, fact in questions:
            with self.subTest(query=query):
                fields = route({"query": query})
                self.assertEqual(fields["route"], expected)
                payload = {k: v for k, v in fields.items() if k != "route" and v}
                tool = "campus_lab_entry" if expected == "lab" else "campus_" + expected
                public = call(tool, payload)
                for data in (
                    public,
                    json.dumps(public),
                    [{"text": json.dumps(public), "data": None}],
                    {
                        "data": {
                            "is_error": False,
                            "content": [[{"text": json.dumps(public)}]],
                        }
                    },
                ):
                    out = render(dict(fields, data=data))
                    self.assertEqual(out["matched"], "yes")
                    self.assertIn(fact, out["answer"])
                    self.assertEqual(
                        render(dict(fields, is_error=True, data=data))["matched"], "no"
                    )

    def test_keep_original_route(self):
        for query in (
            "普通教室预约",
            "机房电脑坏了要报修",
            "图书馆国庆节几点开门",
            "预约机房后怎么取消",
            "我不想预约机房",
            "奖学金和助学金对比一下",
            "学号000000，图书馆几点开门",
            "我符合国家助学金条件吗？",
            "我想预约机房，还想请假",
            None,
            "问" * 121,
        ):
            self.assertEqual(
                route({"query": query}),
                {"question": "", "project": "", "route": "guide"},
            )

    def test_fail_closed(self):
        for value in (
            "",
            None,
            {"matched": False},
            '{"error": "timeout"}',
            [{"text": "error"}],
            {"url": "https://example.org/"},
            {"isError": True, "url": "https://lab.nebulark.me/"},
            {"project": "国家奖学金", "source": "测试", "amount": "10000 元"},
        ):
            for query in ("预约机房", "国家助学金多少钱", "图书馆几点开门"):
                out = render(dict(route({"query": query}), data=value))
                self.assertEqual(out, {"answer": "GUIDE", "matched": "no"})
