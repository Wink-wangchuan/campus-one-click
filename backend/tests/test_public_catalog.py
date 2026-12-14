import unittest

from unittest.mock import patch

from backend.pilot import cohort
from agentarts.build_public_catalog import ROOT, build
from agentarts.campus_mcp.campus_public.lookup import ALIASES, CATALOG, lookup


class PublicCatalogTests(unittest.TestCase):
    def test_snapshot_matches_guides_and_policies(self):
        self.assertEqual(build(), CATALOG, "请重新生成公开快照并复核变更")
        self.assertEqual(len(CATALOG["aid"]), 4)
        self.assertTrue(set(ALIASES) <= {entry["question"] for entry in CATALOG["faq"]})
        for entry in CATALOG["faq"]:
            for question in [entry["question"], *ALIASES.get(entry["question"], [])]:
                self.assertEqual(lookup("你好，请问" + question + "？"), entry)

    @patch.dict("os.environ", {"CAMPUS_PILOT_USERS": "student,staff01,TEST-A,demo1,staff-12"})
    def test_invitation_excludes_demo_accounts(self):
        for uid in ("student", "staff01", "TEST-A", "demo1"):
            self.assertEqual(cohort(dict(user_id=uid, role="学生")), "demo")
        self.assertEqual(cohort(dict(user_id="staff-12", role="教师")), "pilot")
        self.assertEqual(cohort(dict(user_id="staff-12", role="管理员")), "other")

    def test_college_grant_consistent_in_guide_and_faq(self):
        amount = CATALOG["aid"]["国家助学金"]["amount"]
        campus, national = amount.split("全国参考：")
        self.assertIn("每人每学期", campus)
        self.assertIn("学生提供", campus)
        self.assertIn("每人每年平均", national)
        for prefix in ("xg-02", "xg-06"):
            doc, = (ROOT / "data/kb").glob(prefix + "_*.md")
            parts = [line for line in doc.read_text(encoding="utf-8").splitlines() if "3700" in line]
            self.assertEqual(len(parts), 2)
            self.assertEqual(sum(line.startswith("问：") for line in parts), 1)
            for line in parts:
                self.assertIn(campus, line)
                self.assertIn(national, line)

    def test_qualified_requests_are_not_exact_matches(self):
        for question in ["图书馆寒假几点开门", "图书馆几点开门，周末呢？", "研究生国家奖学金多少钱",
                         "校园卡怎么挂失和补办", "我不同意请假三天谁批", None]:
            self.assertIsNone(lookup(question))
