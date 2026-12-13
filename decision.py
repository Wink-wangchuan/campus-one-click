# -*- coding: utf-8 -*-
"""
decision.py —— 决策子智能体（"能算"这一层）
================================================================
【这个文件干什么】
回答"我这种情况能申请哪几项资助/够不够毕业条件"这类问题。分三步：
  1) 把用户的话解析成"个人画像"（extract_profile）——自然语言 → 结构化字段；
  2) 交给政策规则引擎做判定（policy_rules.evaluate_all）——确定性推理；
  3) 把结果渲染成人话（policy_rules.render_advice）——每条结论都带官方出处。

【为什么要单独做一个子智能体，而不是让知识库问答顺手回答】
"奖学金多少钱"是检索问题（知识库就够），
"我 82 分、困难认定过了，能报哪几项"是决策问题（需要推理 + 个性化 + 可溯源）。
把决策单独拆出来，才能：① 保证判定可复现；② 单独评估"判定一致率"；③ 单独做合规处理。

【合规设计（重点）】
个人画像属于敏感信息，处理原则是"**用完即弃**"：
  * 不落库：画像只存在于本次请求的内存里，不写入任何文件；
  * 日志脱敏：观测日志里记录的问题文本会把数字掩码（`Tracer.mask_question`），
    这样日志里看不出"82 分""排名 18%"这类个人信息；
  * 边界声明：判定只是预判，最终以学校官方认定为准（写在回答末尾）。
================================================================
"""

import re

from policy_rules import evaluate_all, render_advice

# 画像字段清单（演示页面按这个生成表单；接口调用时按这些字段传值）
PROFILE_FIELDS = [
    {"key": "grade", "label": "年级", "type": "int", "example": 2,
     "hint": "1=大一 2=大二 3=大三 4=大四"},
    {"key": "gpa", "label": "平均学分绩点", "type": "float", "example": 2.8},
    {"key": "gpa_rank_pct", "label": "成绩排名（百分位）", "type": "float", "example": 18,
     "hint": "越小越好，前 10% 填 10"},
    {"key": "avg_score", "label": "学年平均成绩", "type": "float", "example": 82},
    {"key": "discipline", "label": "违纪记录", "type": "str", "example": "无",
     "hint": "无 / 有"},
    {"key": "poverty_certified", "label": "已通过困难认定", "type": "bool", "example": True},
    {"key": "failed_courses", "label": "不及格课程门数", "type": "int", "example": 0},
    {"key": "credits_ok", "label": "学分已修满", "type": "bool", "example": False},
    {"key": "defense_ok", "label": "答辩已通过", "type": "bool", "example": False},
    {"key": "transfer_quota", "label": "转入专业有名额", "type": "bool", "example": True},
]


# ----------------------------------------------------------------------
# 一、自然语言 → 画像（规则抽取）
# ----------------------------------------------------------------------
# 说明：这里用正则做抽取，是为了让项目离线可跑。
# 在 AgentArts 上，这一步应该交给"大模型节点"：让模型输出 JSON（结构化抽取），
# 规则抽取只作为兜底。两者结合是官方文档里推荐的做法。
_GRADE_MAP = {"大一": 1, "大二": 2, "大三": 3, "大四": 4, "一年级": 1, "二年级": 2, "三年级": 3, "四年级": 4}
_NEG = ["没", "无", "没有", "未", "不"]


def _negated(text: str, idx: int, span: int = 6) -> bool:
    """判断某个关键词前面一小段里有没有否定词（用来区分"没违纪"和"违纪"）。"""
    seg = text[max(0, idx - span):idx]
    return any(n in seg for n in _NEG)


def extract_profile(text: str) -> dict:
    """
    从一句话里抽出画像字段。抽不到的字段就不放进结果——
    决策引擎会把"缺失字段"变成"追问"，而不是替用户猜。
    """
    p = {}

    # 年级：大二 / 二年级
    for k, v in _GRADE_MAP.items():
        if k in text:
            p["grade"] = v
            break
    m = re.search(r"第([一二三四1-4])学期", text)
    if "grade" not in p and m:
        p["grade"] = {"一": 1, "二": 2, "三": 3, "四": 4}.get(m.group(1), None)

    # 成绩排名：排名 18% / 前 10%
    m = re.search(r"排名[^\d%]{0,6}(\d{1,3}(?:\.\d)?)\s*%", text) or \
        re.search(r"前\s*(\d{1,3}(?:\.\d)?)\s*%", text)
    if m:
        p["gpa_rank_pct"] = float(m.group(1))

    # 平均成绩：平均 82 分
    m = re.search(r"(?:平均|均分)[^\d]{0,4}(\d{2,3}(?:\.\d)?)\s*分", text)
    if m:
        p["avg_score"] = float(m.group(1))

    # 绩点：绩点 2.8 / GPA 2.8
    m = re.search(r"(?:绩点|GPA|gpa)[^\d]{0,4}(\d(?:\.\d{1,2})?)", text)
    if m:
        p["gpa"] = float(m.group(1))

    # 违纪：没违纪 / 有违纪
    if "违纪" in text:
        i = text.index("违纪")
        p["discipline"] = "有" if not _negated(text, i) else "无"

    # 困难认定：认定过了 / 没认定
    if "认定" in text:
        i = text.index("认定")
        if "困难" in text:
            p["poverty_certified"] = not _negated(text, i)

    # 不及格：没有不及格 / 挂了 2 门
    if "不及格" in text or "挂科" in text or "挂了" in text:
        m = re.search(r"(?:挂了|有)\s*(\d+)\s*门", text)
        if m:
            p["failed_courses"] = int(m.group(1))
        else:
            i = text.index("不及格") if "不及格" in text else text.index("挂")
            p["failed_courses"] = 0 if _negated(text, i) else 1

    # 学分 / 答辩 / 名额
    if "学分" in text:
        p["credits_ok"] = ("修满" in text) and not _negated(text, text.index("修满"))
    if "答辩" in text:
        p["defense_ok"] = ("通过" in text or "过了" in text) and not _negated(text, text.index("答辩"))
    if "名额" in text:
        p["transfer_quota"] = not _negated(text, text.index("名额"))

    return {k: v for k, v in p.items() if v is not None}


def guess_keyword(question: str) -> str:
    """判断用户问的是哪一类政策（用来缩小判定范围，避免把不相关的政策也念一遍）。"""
    if any(w in question for w in ["奖学金", "励志"]):
        return "奖学金"
    if "助学金" in question:
        return "助学金"
    if "贷款" in question:
        return "贷款"
    if "转专业" in question:
        return "转专业"
    if "毕业" in question:
        return "毕业"
    return ""


# 资助类主题词：问到这些时只评估「资助」类政策，不把转专业/毕业审核也算进"待确认"——
# 画像里本来就只描述了家庭经济与成绩，拿它去判学籍异动只会凭空多出无关的追问项。
_AID_WORDS = ["资助", "奖助", "补助", "助学", "困难", "贫困", "能报哪", "能申请哪些",
              "能拿", "补助金", "勤工助学", "能申请什么"]


def guess_category(question: str) -> str:
    """
    判断该限定到哪个政策类别。返回 "资助" / "办事" / ""（不限）。

    为什么需要它：evaluate_all 在不限类别时会把全部 6 条政策都判一遍，
    于是"我能申请哪些资助"会连带把"转专业资格""毕业资格审核"列进待确认清单，
    用户看到一堆与自己无关的追问。限定类别后，追问就只围绕用户真正在问的事。
    """
    if any(w in question for w in _AID_WORDS):
        return "资助"
    if any(w in question for w in ["转专业", "毕业", "学籍", "休学", "复学"]):
        return "办事"
    return ""


# ----------------------------------------------------------------------
# 二、决策子智能体的处理入口
# ----------------------------------------------------------------------
def decide(question: str, profile: dict = None) -> dict:
    """
    参数：
      question —— 用户的问题（用来抽取画像 + 判断问的是哪类政策）
      profile  —— 可选。如果调用方（比如前端表单）已经提供了结构化画像，就用它，
                  不用再从问题里抽。两种入口都支持，实际项目里表单更常用。
    返回：
      {
        "answer":      给用户看的建议文本（带出处）
        "profile":     本次使用的画像（只返回给本次请求，不落库）
        "eligible":    符合的政策名列表
        "blocked":     不符合的政策名列表
        "need_info":   待确认的政策名列表
        "conflicts":   互斥提示
        "timeline":    时间线
        "sources":     出处列表（评估"可溯源率"用）
      }
    """
    from policy_rules import decision_details

    prof = dict(profile or {})
    # 表单没给的字段，尝试从问题里抽（两者合并，表单优先）
    for k, v in extract_profile(question).items():
        prof.setdefault(k, v)

    kw = guess_keyword(question)
    cat = "" if kw else guess_category(question)
    result = evaluate_all(prof, keyword=kw, category=cat)
    answer = render_advice(result, prof)

    # 收集出处（每条结论都要有出处，评估器会检查这一项）
    sources = []
    for it in result["eligible"] + result["blocked"] + result["need_info"]:
        src = it["policy"]["source"]
        if src not in sources:
            sources.append(src)

    return {
        "answer": answer,
        "profile": prof,
        "eligible": [it["policy"]["name"] for it in result["eligible"]],
        "blocked": [it["policy"]["name"] for it in result["blocked"]],
        "need_info": [it["policy"]["name"] for it in result["need_info"]],
        "conflicts": result["conflicts"],
        "timeline": result["timeline"],
        "sources": sources,
        "details": decision_details(result),
    }
