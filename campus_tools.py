"""只读工具。云端识别部门，本地核对可办理事项，前端再与启用目录取交集。"""
from decision import decide

# 只根据真实工作流事件选部门。回答正文和调用方都不能指定写操作。
ROUTES = {
    "jiaowuzhushou": {
        "在读证明": ("在读证明", "在校证明", "学籍证明", "学生身份证明", "证明我在读"),
        "成绩单打印": ("成绩单", "打印成绩"),
        "档案借阅": ("借阅档案", "档案借阅", "借档", "学籍档案"),
    },
    "xuegongzhushou": {
        "请假销假": ("请假", "销假", "事假", "病假"),
        "奖助学金申请": ("奖学金", "助学金", "奖助", "国奖", "励志奖", "困难认定"),
    },
    "houqinzhushou": {
        "场地预约": ("场地预约", "预约场地", "场地借用", "预约教室", "预约会议室", "借教室"),
        "宿舍调换": ("调换宿舍", "宿舍调换", "换宿舍", "换寝", "调宿"),
        "校园卡补办": ("校园卡", "饭卡", "一卡通"),
    },
}

# 速查只覆盖校园卡和单项资助。机房入口由 LabWise 处理，不生成校内场地申请。
ROUTES["xiaoyuanzhinansucha"] = {
    "校园卡补办": ROUTES["houqinzhushou"]["校园卡补办"],
    "奖助学金申请": ROUTES["xuegongzhushou"]["奖助学金申请"],
}


def plan_service(args):
    route = args["workflow"]
    catalog = ROUTES.get(route, {})
    question = args["question"]
    names = [name for name, words in catalog.items() if any(w in question for w in words)]
    if len(names) != 1:
        return {"status": "clarify" if names else "guide", "choices": names}
    name = names[0]
    result = {"status": "matched", "service": name, "checks": []}
    if name == "在读证明":
        result["checks"] = ["确认使用场景、份数和语言版本", "准备学生证姓名页照片"]
        if any(w in question for w in ("签证", "出国")):
            result["checks"].append("签证、出国用途还需准备身份证正面照片")
    elif name == "奖助学金申请":
        result["policy"] = "奖学金" if "奖学金" in question or "国奖" in question else "资助"
        result["checks"] = ["先核对申请条件与互斥项目，再按所选项目准备材料"]
    elif name == "校园卡补办":
        if any(w in question for w in ("丢", "遗失", "挂失", "不见")):
            result["checks"] = ["先办理挂失，确认需要新卡后再申请补办"]
        elif "补办" not in question:
            return {"status": "guide", "choices": []}
    return result


def evaluate_policy(args):
    from backend.service import read_profile, read_text
    result = decide(read_text(args, "question", 1200), read_profile(args))
    result.pop("profile")
    return result
