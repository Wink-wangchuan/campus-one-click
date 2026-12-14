import json
import unittest

from agentarts.pilot_pairs import summarize


class PairTests(unittest.TestCase):
    def setUp(self):
        self.pair = ["PA91", "学生", "教务", "指南", "A", "80", "是", "B", "40", "是", ""]

    def test_no_success_does_not_imply_zero_time(self):
        self.assertIsNone(summarize([])["指南减问答中位秒数"])
        row = self.pair.copy()
        row[9] = "否"
        report = summarize([row])
        self.assertEqual(report["通过数"], {"指南": 1, "问答": 0})
        self.assertIsNone(report["指南减问答中位秒数"])

    def test_deduplicates_people_preserves_negative_difference(self):
        row = self.pair.copy()
        row[2], row[5], row[8] = "学工", "15", "75"
        report = summarize([self.pair, row])
        self.assertEqual(report["参与人数"], 1)
        self.assertEqual(report["指南减问答中位秒数"], -10)
        self.assertNotIn(row[0], json.dumps(report))

    def test_invalid_or_repeated_task(self):
        with self.assertRaises(ValueError):
            summarize([self.pair, self.pair])
        for idx, value in [(0, "student"), (5, "NaN"), (8, "181"), (7, "A"), (9, "")]:
            row = self.pair.copy()
            row[idx] = value
            with self.assertRaises(ValueError):
                summarize([row])
