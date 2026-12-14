"""从项目指南生成应用和云端共用的只读快照。运行 python agentarts/build_public_catalog.py。"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "agentarts/campus_mcp/campus_public/catalog.json"
# 只选择语义独立的问答，排除省略事项、故障报修、带个人信息或联系电话的内容。
PUBLISHED = {
    "jw-01": ["在读证明最快多久能拿到", "成绩单每学期免费几份", "成绩刚公布觉得分数不对怎么办",
              "考试当天生病来不及提前申请缓考怎么办", "档案可以自己带走吗"],
    "jw-06": ["休学期满忘记复学怎么办", "毕业审核什么时候开始", "毕业证丢了能补原件吗"],
    "ts-04": ["图书馆几点开门、几点关门", "本科生一次能借几本书", "图书可以续借几次", "图书逾期一天多少钱", "研讨间怎么预约"],
    "xg-02": ["请假 3 天以内由谁审批", "病假证明什么时候交"],
    "xg-06": ["国家奖学金一年多少钱", "国家励志奖学金一年多少钱", "国家助学金分几档，分别是多少钱",
              "国家奖学金和国家励志奖学金能同时拿吗", "困难认定结果有效期多久", "申请助学金一定要先做困难认定吗"],
    "hq-06": ["场地预约要提前几天提交", "宿舍调换一般多久办完", "调换宿舍需要先协商吗", "假期可以留宿吗"],
    "xk-05": ["校园卡丢了怎么挂失", "补办校园卡要多少钱", "临时卡能用几天", "校园卡一次最多充多少钱"],
}


def build():
    faq = []
    for doc_id, questions in PUBLISHED.items():
        path, = (ROOT / "data/kb").glob(doc_id + "_*.md")
        lines = path.read_text(encoding="utf-8").splitlines()
        section = ""
        found = set()
        for line in lines:
            if line.startswith("## "):
                section = line[3:].strip()
            if not line.startswith("问：") or "答：" not in line:
                continue
            q, answer = line[2:].split("答：", 1)
            q = q.rstrip("？")
            if q in questions:
                if not section or not answer or q in found:
                    raise ValueError(f"指南条目不完整或重复 {doc_id} {q}")
                found.add(q)
                faq.append(dict(question=q, answer=answer, doc_id=doc_id,
                                doc=lines[0].lstrip("# "), section=section))
        if found != set(questions):
            raise ValueError(f"请复核 {doc_id} 的条目 {set(questions) - found}")
    policies = json.loads((ROOT / "data/policies.json").read_text(encoding="utf-8"))
    aid = {p["name"]: {"amount": p["amount"], "source": p["source"]}
           for p in policies["policies"] if p["id"] in {"P1", "P2", "P3", "P4"}}
    return {"faq": faq, "aid": aid}


if __name__ == "__main__":
    data = build()
    TARGET.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(len(data["faq"]), "条问答", len(data["aid"]), "项资助标准")
