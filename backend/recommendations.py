"""从同一次判定生成可选的工作台摘要，不复制个人条件、原话和命中值。"""
from datetime import datetime, timedelta, timezone

AWARDS = ("国家奖学金", "国家励志奖学金", "国家助学金")
TOPICS = {"生源地信用助学贷款": "助学贷款", "转专业资格": "转专业", "毕业资格审核": "毕业"}


def summarize(result, month=None):
    current = month or datetime.now(timezone(timedelta(hours=8))).month
    months = {t["name"]: t["month"] for t in result["timeline"]}
    rows = []
    for status in ("eligible", "need_info", "blocked"):
        items = result["details"][status]
        if status == "eligible":
            items = sorted(items, key=lambda item: (months[item["name"]] - current) % 12)
        elif status == "need_info":
            items = sorted(items, key=lambda item: len(item["missing_fields"]))
        for item in items:
            name = item["name"]
            row = {k: item[k] for k in ("name", "deadline", "materials", "source", "missing")}
            row.update(status=status, topic=TOPICS.get(name, name),
                       apply=status == "eligible" and name in AWARDS)
            rows.append(row)
    if not rows:
        return None
    first = rows[0]
    name = first["name"]
    if first["status"] == "eligible":
        action = f"可先准备{name}的材料，并核对本学年办理时间。"
    elif first["status"] == "need_info":
        action = f"建议先补充{name}的条件，还差 {len(first['missing'])} 项。"
    else:
        action = "目前所查项目均有未达条件，请核对填写内容或向对应部门咨询。"
    return {"next": action, "items": rows, "conflicts": [c["message"] for c in result["conflicts"]]}
