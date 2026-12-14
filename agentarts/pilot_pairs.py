"""离线计算同一参与者、同一情境下的配对差，只打印汇总。"""
import argparse
import csv
import json
import math
import re
import statistics
from collections import Counter
from pathlib import Path

COLUMNS = "随机编号,角色,情境,先用哪种方式,指南题号,指南用时（秒）,指南通过,问答题号,问答用时（秒）,问答通过,未通过原因分类".split(",")


def summarize(rows, limit=180):
    people, pairs, diffs = {}, set(), []
    passed, first_counts = Counter(), Counter()
    for line, row in enumerate(rows, 2):
        if len(row) != len(COLUMNS):
            raise ValueError(f"第 {line} 行列数有误")
        code, role, scene, first, a, ta, pa, b, tb, pb, _ = (v.strip() for v in row)
        if not re.fullmatch(r"P[A-Z0-9]{3,7}", code) or role not in ("学生", "教职工"):
            raise ValueError(f"第 {line} 行请使用试用随机编号和指定角色")
        if scene not in ("教务", "学工", "教学场地") or first not in ("指南", "问答") or {a, b} != {"A", "B"}:
            raise ValueError(f"第 {line} 行情境、先后顺序或任务有误")
        if (code, scene) in pairs or people.setdefault(code, role) != role:
            raise ValueError(f"第 {line} 行同一参与者任务重复或角色不一致")
        if pa not in ("是", "否") or pb not in ("是", "否"):
            raise ValueError(f"第 {line} 行必须标明两项是否通过")
        try:
            ta, tb = float(ta), float(tb)
            if not all(math.isfinite(t) and 0 < t <= limit for t in (ta, tb)):
                raise ValueError
        except ValueError:
            raise ValueError(f"第 {line} 行用时须为正数，超时按限时记录") from None
        pairs.add((code, scene))
        first_counts[first] += 1
        passed["指南"] += pa == "是"
        passed["问答"] += pb == "是"
        if pa == pb == "是":
            diffs.append(ta - tb)
    return {"参与人数": len(people), "角色分布": dict(Counter(people.values())),
            "每种方式任务数": len(pairs), "先用方式": dict(first_counts), "通过数": dict(passed),
            "双通过配对数": len(diffs),
            "指南减问答中位秒数": round(statistics.median(diffs), 2) if diffs else None}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", type=Path)
    parser.add_argument("--limit", type=int, default=180)
    parser.add_argument("--json-report", type=Path, help="写出不含个人记录的统计摘要")
    args = parser.parse_args()
    with args.csv_file.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)
        if next(reader, []) != COLUMNS:
            parser.error("请使用试用模板表头")
        try:
            report = summarize(reader, args.limit)
        except ValueError as error:
            parser.error(str(error))
    result = json.dumps(report, ensure_ascii=False, indent=2)
    if args.json_report:
        with args.json_report.open("x", encoding="utf-8") as output:
            output.write(result)
    print(result)
