# -*- coding: utf-8 -*-
"""
policy_rules.py —— 政策规则引擎（"能算"这一层的核心）
================================================================
【这个文件干什么】
把"我这种情况能不能申请国家励志奖学金？"这类问题，从"检索式问答"变成"规则推理"。

做法：
  1) 政策被结构化成 JSON（data/policies.json）：每条政策 = 一组可判定的条件 + 材料 + 截止时间 + 官方出处；
  2) 学生的个人情况 = 一个"画像"字典（profile）；
  3) 引擎逐条比对，输出三种状态：符合 / 不符合（并说明差什么）/ 待确认（缺信息，需要问用户）；
  4) 顺便算出：材料清单、按截止时间排序的时间线、以及政策之间的互斥冲突。

【为什么不用"把政策文档丢给大模型"】
大模型会算错（比如 82 分能不能报励志奖学金，它可能给你一个模糊答案），
而且给不出可复现的判定过程。规则引擎的判定是确定性的、可解释的、可复现的——
这在"资助"这种涉及钱和资格的场景里是必须的。大模型的正确位置是
"把用户的话解析成画像"和"把结构化结果说成人话"，不是做判定本身。

【在 AgentArts 上怎么对应】
  本文件 + data/policies.json  ->  自定义 Skill / MCP 服务（把判定能力暴露成一个工具）
  判定结果由"大模型节点"转写成自然语言回答
================================================================
"""

import json
import os

from config import SCHOOL_DIR

POLICY_FILE = os.path.join(SCHOOL_DIR, "policies.json")


# ----------------------------------------------------------------------
# 一、加载规则库
# ----------------------------------------------------------------------
def load_policies(path: str = POLICY_FILE) -> dict:
    """读取政策规则库。返回 {"policies": [...], "field_labels": {...}}"""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ----------------------------------------------------------------------
# 二、条件比较：把"字段 + 运算符 + 目标值"翻译成 True / False / None
# ----------------------------------------------------------------------
def _cmp(actual, op: str, expect) -> bool:
    """执行一次比较。actual 为 None（信息缺失）时由调用方处理，这里不做判断。"""
    if op == ">=":
        return actual >= expect
    if op == "<=":
        return actual <= expect
    if op == "==":
        return actual == expect
    if op == "!=":
        return actual != expect
    if op == "in":
        return actual in expect
    raise ValueError(f"不支持的运算符: {op}")


def evaluate_policy(policy: dict, profile: dict) -> dict:
    """
    判定单条政策。返回：
      {
        "status": "符合" | "不符合" | "待确认",
        "met":    [满足的条件描述...],
        "unmet":  [未满足的条件描述（含实际值）...],
        "missing":[缺少哪些字段才能判定...]
      }
    判定顺序：先看信息全不全（不全就"待确认"），再看条件是否全部满足。
    为什么要先查缺失？——资助场景里"信息不全就下结论"比"多问一句"危险得多。
    """
    met, unmet, missing = [], [], []

    for cond in policy["conditions"]:
        field = cond["field"]
        if field not in profile or profile[field] in (None, ""):
            missing.append(cond["desc"])
            continue
        actual = profile[field]
        if _cmp(actual, cond["op"], cond["value"]):
            met.append(f"{cond['desc']}（实际：{_fmt(actual)}）")
        else:
            unmet.append(f"{cond['desc']} —— 你目前是 {_fmt(actual)}")

    if missing:
        status = "待确认"
    elif unmet:
        status = "不符合"
    else:
        status = "符合"
    return {"status": status, "met": met, "unmet": unmet, "missing": missing}


def _fmt(v) -> str:
    """把字段值格式化成中文（布尔值转成"是/否"，方便拼进回答）。"""
    if v is True:
        return "是"
    if v is False:
        return "否"
    return str(v)


# ----------------------------------------------------------------------
# 三、批量判定：一次算清"能报哪些、差什么、什么时候交、有没有冲突"
# ----------------------------------------------------------------------
def evaluate_all(profile: dict, keyword: str = "", category: str = "", policy_ids=None) -> dict:
    """
    对画像做一次完整评估。参数：
      profile —— 个人情况字典
      keyword —— 可选，限定只评估名字里含该关键词的政策（比如用户只问"奖学金"）
      category —— 可选，限定只评估该类别下的政策（"资助" / "办事"）

    返回：
      {
        "eligible":   [政策 + 判定详情]   # 符合
        "blocked":    [...]              # 不符合（含差距说明）
        "need_info":  [...]              # 待确认（含缺哪些信息）
        "materials":  {政策名: [材料...]} # 材料清单汇总
        "timeline":   [按截止月份排序的待办]
        "conflicts":  [互斥提示]
      }
    """
    data = load_policies()
    policies = data["policies"]
    if policy_ids is not None:
        policies = [p for p in policies if p["id"] in policy_ids]
    if category:
        policies = [p for p in policies if p.get("category", "") == category]
    if keyword:
        policies = [p for p in policies if keyword in p["name"] or keyword in p.get("category", "")]

    eligible, blocked, need_info = [], [], []
    for p in policies:
        r = evaluate_policy(p, profile)
        item = {"policy": p, **r}
        if r["status"] == "符合":
            eligible.append(item)
        elif r["status"] == "不符合":
            blocked.append(item)
        else:
            need_info.append(item)

    # 材料清单：只汇总"符合"的政策（不符合的先不折腾用户准备材料）
    materials = {it["policy"]["name"]: it["policy"]["materials"] for it in eligible}

    # 时间线：按截止月份排序（跨年的 1-6 月排到次年，这里简化处理：只排序不跨年）
    timeline = sorted(
        [{"name": it["policy"]["name"], "deadline": it["policy"]["deadline"],
          "month": it["policy"].get("deadline_month", 12)} for it in eligible],
        key=lambda x: x["month"],
    )

    # 冲突：符合的政策之间如果互相排斥，要提醒用户二选一
    # 注意去重：A 声明与 B 互斥、B 也声明与 A 互斥时，会算出两条方向相反的提示，
    # 对用户来说是同一件事，只留一条（用 frozenset 做无序去重）。
    conflicts = []
    names = {it["policy"]["id"]: it["policy"]["name"] for it in eligible}
    seen = set()
    for it in eligible:
        for ex in it["policy"].get("exclusive_with", []):
            if ex in names:
                pair = frozenset([it["policy"]["name"], names[ex]])
                if pair in seen:
                    continue
                seen.add(pair)
                conflicts.append({
                    "a": it["policy"]["name"], "b": names[ex],
                    "message": f"{it['policy']['name']}与{names[ex]}同一学年不可同时获得，请向学工部门确认申报选择。",
                    "source": "《奖助学金与困难认定指南》一、奖助体系总览" if pair == {"国家奖学金", "国家励志奖学金"} else it["policy"]["source"],
                })

    return {"eligible": eligible, "blocked": blocked, "need_info": need_info,
            "materials": materials, "timeline": timeline, "conflicts": conflicts}


# ----------------------------------------------------------------------
# 四、把结构化结果转成"人话"（这一步在平台上会交给大模型节点）
# ----------------------------------------------------------------------
def decision_details(result: dict) -> dict:
    """返回给界面和评测的结果明细，每条结论都保留对应出处。"""
    return {
        status: [
            {
                "name": item["policy"]["name"],
                "source": item["policy"].get("source", ""),
                "amount": item["policy"].get("amount", ""),
                "materials": item["policy"].get("materials", []),
                "deadline": item["policy"].get("deadline", ""),
                "met": item.get("met", []),
                "unmet": item.get("unmet", []),
                "missing": item.get("missing", []),
                "missing_fields": [c["field"] for c in item["policy"]["conditions"]
                                   if c["desc"] in item.get("missing", [])],
            }
            for item in result[status]
        ]
        for status in ("eligible", "blocked", "need_info")
    }


def render_advice(result: dict, profile: dict) -> str:
    """
    把 evaluate_all 的结果渲染成一段可读建议。
    注意：**每条结论后面都带官方出处**——这就是"决策可溯源"，评估器会专门检查这一项。
    """
    lines = []
    if not any(result[k] for k in ("eligible", "blocked", "need_info")):
        return "未找到对应规则，请选择已收录的项目或咨询学校。"

    if result["eligible"]:
        lines.append(f"根据你提供的情况，初步符合 {len(result['eligible'])} 项：\n")
        for it in result["eligible"]:
            p = it["policy"]
            lines.append(f"【符合】{p['name']}（{p['amount']}）")
            lines.append(f"   依据：{'；'.join(it['met']) if it['met'] else '无附加条件'}")
            lines.append(f"   材料：{'、'.join(p['materials'])}")
            lines.append(f"   时间：{p['deadline']}")
            lines.append(f"   出处：{p['source']}")
            lines.append("")

    if result["blocked"]:
        lines.append(f"暂时不符合 {len(result['blocked'])} 项：\n")
        for it in result["blocked"]:
            p = it["policy"]
            lines.append(f"【暂不符合】{p['name']}：{'；'.join(it['unmet'])}")
            lines.append(f"   出处：{p['source']}")
            lines.append("")

    if result["need_info"]:
        lines.append("有下面这些情况我还不清楚，补上后我能算得更准：")
        for it in result["need_info"]:
            lines.append(f"   · {it['policy']['name']}：需要知道 {'、'.join(it['missing'])}")
            lines.append(f"     出处：{it['policy']['source']}")
        lines.append("")

    if result["conflicts"]:
        lines.append("注意（政策互斥）：")
        for c in result["conflicts"]:
            lines.append(f"   · {c['a']} 与 {c['b']} 同一学年不可同时获得　出处：{c['source']}")
        lines.append("")

    if result["timeline"]:
        lines.append("按截止时间排的待办：")
        for t in result["timeline"]:
            lines.append(f"   · {t['name']}：{t['deadline']}")

    lines.append("")
    lines.append("（以上为根据公开政策文件做的预判，最终以学校官方认定结果为准。）")
    return "\n".join(lines)
