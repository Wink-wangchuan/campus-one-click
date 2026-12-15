"""将 AgentArts MCP 节点的只读结果转换为有出处的正文，失败或未命中时交还原知识库。"""
import json


def main(args: dict) -> dict:
    miss = {"answer": "GUIDE", "matched": "no"}
    if args.get("is_error") not in (False, None):
        return miss
    obj = args.get("data")
    for _ in range(9):
        if isinstance(obj, str):
            if len(obj) > 12000:
                return miss
            try:
                obj = json.loads(obj)
            except ValueError:
                return miss
        elif isinstance(obj, list) and len(obj) == 1:
            obj = obj[0]
        elif isinstance(obj, dict):
            if obj.get("is_error") or obj.get("isError") or obj.get("error"):
                return miss
            if "content" in obj:
                obj = obj["content"]
            elif "text" in obj:
                obj = obj["text"]
            elif "data" in obj:
                obj = obj["data"]
            else:
                break
        else:
            return miss
    if not isinstance(obj, dict):
        return miss
    route = args.get("route")
    if route == "lab" and obj.get("url") == "https://lab.nebulark.me/":
        answer = "请进入 LabWise 预约实验室机房：" + obj["url"] + "\n选择机房和时段后提交，当前尚未创建预约。"
    elif (route == "aid" and args.get("project") and args["project"] == obj.get("project")
          and all(isinstance(obj.get(k), str) and obj[k].strip() for k in ("amount", "source"))):
        answer = obj["project"] + "：" + obj["amount"] + "\n出处：" + obj["source"]
    elif (route == "faq" and obj.get("matched") is True and args.get("question")
          and args["question"] == obj.get("question")
          and all(isinstance(obj.get(k), str) and obj[k].strip() for k in ("doc", "section", "answer", "doc_id"))):
        answer = obj["answer"] + "\n出处：《" + obj["doc"] + "》" + obj["section"] + "（" + obj["doc_id"] + "）"
    else:
        return miss
    return {"matched": "yes", "answer": answer}
