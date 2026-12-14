"""只做整句等价匹配。附加条件、例外、多事项、含糊追问均留给主工作流。"""
import json
import re
import unicodedata
from pathlib import Path

CATALOG = json.loads(Path(__file__).with_name("catalog.json").read_text(encoding="utf-8"))
ALIASES = {
    "在读证明最快多久能拿到": ["在读证明多久能开出来", "申请在读证明需要多久", "开在读证明要多久", "在读证明多久能办好"],
    "成绩单每学期免费几份": ["成绩单免费几份", "成绩单每学期可以免费打印几份"],
    "图书馆几点开门、几点关门": ["图书馆几点开门", "图书馆几点关门", "图书馆开放时间", "图书馆什么时候开放"],
    "国家奖学金一年多少钱": ["国家奖学金多少钱", "本专科生国家奖学金一年多少钱", "国奖一年多少钱"],
    "国家励志奖学金一年多少钱": ["国家励志奖学金多少钱", "本专科生国家励志奖学金一年多少钱"],
    "请假 3 天以内由谁审批": ["请假三天以内由谁审批", "请假三天谁批", "请假3天谁审批"],
    "场地预约要提前几天提交": ["场地预约要提前几天", "场地预约需要提前多久提交", "预约场地要提前几天"],
    "宿舍调换一般多久办完": ["换宿舍要多久", "宿舍调换需要多久"],
    "校园卡丢了怎么挂失": ["校园卡怎么挂失", "一卡通丢了怎么挂失"],
    "补办校园卡要多少钱": ["校园卡补办多少钱", "补办校园卡多少钱"],
}


def normalize(text):
    s = unicodedata.normalize("NFKC", text)
    s = re.sub(r"[\s,、。?!]+", "", s)
    return re.sub(r"^(?:你好)?(?:请问一下|请问|我想知道|想问一下)?", "", s)


INDEX = {}
for row in CATALOG["faq"]:
    for sentence in [row["question"], *ALIASES.get(row["question"], ())]:
        key = normalize(sentence)
        if key in INDEX and INDEX[key] != row:
            raise ValueError("问答别名冲突")
        INDEX[key] = row


def lookup(question):
    return INDEX.get(normalize(question)) if isinstance(question, str) and len(question) <= 120 else None
