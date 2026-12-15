"""独立的只读 MCP stdio 服务。启动只依赖 Python 标准库和随包附带的公开目录。"""
import json
import sys
from importlib.metadata import version, PackageNotFoundError

from .lookup import CATALOG, lookup

try:
    VERSION = version("campus-guide-mcp")
except PackageNotFoundError:
    VERSION = "dev"

PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")


def tool(name, description, **fields):
    return {
        "name": name, "description": description,
        "inputSchema": {"type": "object", "properties": fields,
                        "required": list(fields), "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    }


TOOLS = [
    tool("campus_faq", "核对单项校园常见问题。不传个人信息。matched 为 false 时请检索部门指南。",
         question={"type": "string", "minLength": 1, "maxLength": 120}),
    tool("campus_aid", "核对本专科单项资助的标准与依据。须保留适用范围、周期和上限，不承诺获奖。",
         project={"type": "string", "enum": list(CATALOG["aid"])}),
    tool("campus_lab_entry", "获取实验室机房预约入口，不创建预约。普通教室和故障报修不适用。"),
]


def call(name, args):
    if name == "campus_faq" and set(args) == {"question"}:
        q = args["question"]
        if isinstance(q, str) and q.strip() and len(q) <= 120:
            hit = lookup(q)
            return {"matched": bool(hit), **(hit or {})}
    if name == "campus_aid" and set(args) == {"project"}:
        project = args["project"]
        if isinstance(project, str) and project in CATALOG["aid"]:
            return {"project": project, **CATALOG["aid"][project]}
    if name == "campus_lab_entry" and not args:
        return {"url": "https://lab.nebulark.me/", "service": "实验室机房预约",
                "instruction": "请到 LabWise 选择时段并提交，本次未创建预约。"}
    return None


def error(rid, code, message):
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


def handle(req):
    if not isinstance(req, dict) or req.get("jsonrpc") != "2.0" or not isinstance(req.get("method"), str):
        return error(None, -32600, "Invalid request")
    if "id" not in req:
        return None  # 通知没有应答，包括 notifications/initialized 和 cancelled。
    rid, method, params = req["id"], req["method"], req.get("params", {})
    if not isinstance(params, dict):
        return error(rid, -32602, "Invalid params")
    if method == "initialize":
        protocol = params.get("protocolVersion")
        result = {
            "protocolVersion": protocol if protocol in PROTOCOLS else PROTOCOLS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "campus-guide", "version": VERSION},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        args = params.get("arguments", {})
        data = call(params.get("name"), args) if isinstance(args, dict) else None
        if data is None:
            return error(rid, -32602, "Unknown tool or invalid arguments")
        result = {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
                  "isError": False}
    else:
        return error(rid, -32601, "Method not found")
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def main():
    # 标准输出只写 UTF-8 协议消息，避免 Windows 控制台编码或日志污染协议。
    for line in sys.stdin.buffer:
        try:
            reply = handle(json.loads(line.decode("utf-8")))
        except (ValueError, RecursionError):
            reply = error(None, -32700, "Parse error")
        if reply is not None:
            sys.stdout.buffer.write(json.dumps(reply, ensure_ascii=True).encode("ascii") + b"\n")
            sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
