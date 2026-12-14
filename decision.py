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
    {"key": "comprehensive_rank_pct", "label": "综合考评排名（百分位）",
     "type": "float", "example": 9, "hint": "独立于成绩排名，前 10% 填 10"},
    {"key": "avg_score", "label": "学年平均成绩", "type": "float", "example": 82},
    {"key": "discipline", "label": "违纪记录", "type": "str", "example": "无",
     "hint": "无 / 有"},
    {"key": "poverty_certified", "label": "已通过困难认定", "type": "bool", "example": True},
    {"key": "failed_courses", "label": "不及格课程门数", "type": "int", "example": 0},
    {"key": "credits_ok", "label": "学分已修满", "type": "bool", "example": False},
    {"key": "defense_ok", "label": "答辩已通过", "type": "bool", "example": False},
    {"key": "transfer_exam", "label": "已通过转入学院考核", "type": "bool", "example": True},
    {"key": "transfer_quota", "label": "转入专业有名额", "type": "bool", "example": True},
]


# ----------------------------------------------------------------------
# 一、自然语言 → 画像（规则抽取）
# ----------------------------------------------------------------------
# 说明：这里用正则做抽取，是为了让项目离线可跑。
# 在 AgentArts 上，这一步应该交给"大模型节点"：让模型输出 JSON（结构化抽取），
# 规则抽取只作为兜底。两者结合是官方文档里推荐的做法。
_GRADE_MAP = {"大一": 1, "大二": 2, "大三": 3, "大四": 4, "一年级": 1, "二年级": 2, "三年级": 3, "四年级": 4}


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
    # 两项排名必须独立提供。综测排名不能推导学习成绩排名，反之亦然。
    for match in re.finditer(
        r"(?P<label>综合考评|综合测评|综测|综合|学习成绩|成绩|学业|绩点)?"
        r"\s*(?:排名|名次|排)?\s*(?:其实|实际|更正)?(?:在|是|为|改为|改成)?\s*前?\s*(\d+(?:\.\d+)?)\s*[%％]", text
    ):
        label = match["label"]
        if not label and not re.search("排名|名次|前", match[0]):
            continue
        if re.search(r"(未|不|没有|没)(进入|达到|到|在)?\s*$", text[:match.start()]):
            continue
        key = ("comprehensive_rank_pct" if label and label.startswith("综")
               else "gpa_rank_pct")
        if 0.01 <= float(match[2]) <= 100:
            p[key] = float(match[2])

    # 平均成绩：平均 82 分
    m = re.search(r"(?:平均(?:成绩|分)?|均分)\s*(?:是|为|[:：])?\s*(\d{1,3}(?:\.\d{1,2})?)(?![\d.]|\s*[%％])", text)
    if m and 0 <= float(m[1]) <= 100:
        p["avg_score"] = float(m.group(1))

    # 绩点：绩点 2.8 / GPA 2.8
    m = re.search(r"(?:绩点|GPA|gpa)\s*(?:是|为|[:：])?\s*(\d(?:\.\d{1,2})?)(?![\d.%％])", text)
    if m:
        p["gpa"] = float(m.group(1))

    # 未陈述的事实保留为空，避免把“是否通过认定”等疑问判为肯定。
    for part in re.split(r"[，,。！；;、\n]", text):
        if re.search(r"(?:无|没有|没|未曾|从未)(?:任何)?违纪", part):
            p["discipline"] = "无"
        elif re.search(r"有违纪|违纪过", part):
            p["discipline"] = "有"
        part = re.sub(r"([一二两三四五六七八九十])(?=门(?:课)?(?:挂科|不及格)|门(?:课)?$)",
                      lambda m: str(1 + "一二三四五六七八九十".index(m[1].replace("两", "二"))), part)
        m = re.search(r"(\d+)\s*门(?:课)?(?:挂科|不及格)|(?:挂科|挂了?|不及格)\s*(\d+)\s*门", part)
        if m and len(m[1] or m[2]) <= 3 and int(m[1] or m[2]) <= 200:
            p["failed_courses"] = int(m[1] or m[2])
        elif re.search(r"(?:无|没有|没|未)(?:挂科|不及格)", part):
            p["failed_courses"] = 0
        for field, topic, yes, no in (
            ("poverty_certified", r"困难认定", r"通过|已认定|认定过了|认定成功", r"未|没|不通过|未通过"),
            ("credits_ok", r"学分", r"修满|已满", r"未修满|没修满|未满|不够"),
            ("defense_ok", r"答辩", r"通过|过了", r"未通过|没通过|未过|没过|不通过|未进行"),
            ("transfer_exam", r"转入学院考核", r"通过|过了", r"未通过|没通过|未过|没过|不通过"),
            ("transfer_quota", r"名额", r"有(接收)?名额|名额充足", r"没有|无名额|没名额|名额已满"),
        ):
            if not re.search(topic, part) or re.search("是否|有没有|能否|吗", part):
                continue
            if re.search(no, part):
                p[field] = False
            elif re.search(yes, part):
                p[field] = True
    return p


def policy_scope(question):
    """优先按提问中点名的政策筛选，允许同时比较多个项目。"""
    scope = set()
    if "国家奖学金" in question or "国奖" in question:
        scope.add("P1")
    if "励志" in question:
        scope.add("P2")
    if "奖学金" in question and not scope:
        scope.update(("P1", "P2"))
    if not scope and any(t in question for t in ("能申请哪些","能申请什么","能报哪")) and not any(t in question for t in ("毕业","转专业","贷款","助学","奖助")):
        scope.update(("P1", "P2", "P3", "P4"))
    if "奖助" in question:
        scope.update(("P1", "P2", "P3"))
    elif "助学金" in question:
        scope.add("P3")
    if "贷款" in question:
        scope.add("P4")
    if "转专业" in question:
        scope.add("P5")
    if "毕业" in question:
        scope.add("P6")
    if not scope and any(w in question for w in ("资助", "补助", "助学", "困难", "贫困")):
        scope.update(("P1", "P2", "P3", "P4"))
    return scope or None


def decide(question: str, profile: dict = None, keyword: str = "") -> dict:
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

    if keyword == "全部项目":
        scope = None
        keyword = ""
    else:
        scope = policy_scope(keyword or question)
    result = evaluate_all(prof, keyword=keyword if not scope else "", policy_ids=scope)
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
        "materials": result["materials"],
        "sources": sources,
        "details": decision_details(result),
    }
