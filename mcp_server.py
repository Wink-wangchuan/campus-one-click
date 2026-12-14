# -*- coding: utf-8 -*-
"""
mcp_server.py —— 校园办事通 MCP 服务（stdio）
================================================================
把「能算 / 能办 / 能查」这三类确定性能力暴露成 MCP 工具，供 AgentArts 主控
（或其他支持 MCP 的客户端）直接调用：

  · plan_service          根据云端路由提供办理建议
  · search_knowledge      知识库检索（带文档名与分值，供回答带出处）
  · evaluate_policy       奖助/毕业/转专业资格判定（纯规则，结果可复现）
  · submit_repair_ticket  建报修工单（落库，返回工单号）
  · query_ticket          按工单号查进度（含状态流转历史）

协议：MCP 标准 stdio 传输（JSON-RPC 2.0，一行一条消息）。
启动：
  python mcp_server.py                        # stdio（本地 MCP 客户端 / AgentArts 本地桥）
  python mcp_server.py --http --port 8095     # HTTP（POST / 收 JSON-RPC；只绑 127.0.0.1）
为什么两种都要：stdio 适合本机联调与复现；HTTP 适合被平台侧以"自定义 MCP 服务"接入
（公网暴露需自己在前面加网关/反代，本文件不负责鉴权与 TLS）。

只读/写本地 SQLite，不依赖任何外部网络；密钥不落在本文件。
"""

import argparse
import json
import sys
from campus_tools import evaluate_policy as tool_evaluate_policy, plan_service

PROTOCOL = "2024-11-05"
SERVER_INFO = {"name": "campus-one-click-mcp", "version": "1.0.0"}

READ_ONLY = {"search_knowledge", "evaluate_policy", "plan_service"}
TOOLS = [
    {
        "name": "plan_service",
        "description": "根据实际 AgentArts 部门工作流和问题查找校园办理入口、准备清单。不提交申请。",
        "inputSchema": {"type": "object", "properties": {
            "workflow": {"type": "string", "enum": ["jiaowuzhushou", "xuegongzhushou", "houqinzhushou"]},
            "question": {"type": "string", "minLength": 1, "maxLength": 1200},
        }, "required": ["workflow", "question"]},
    },
    {
        "name": "search_knowledge",
        "description": "在校内办事指南知识库里检索片段，返回文档名、分值与正文，用于给出带出处的回答。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "学生原话里的事项或问题"},
                "top_k": {"type": "integer", "description": "返回片段数，默认 5", "minimum": 1, "maximum": 10},
            },
            "required": ["query"],
        },
    },
    {
        "name": "evaluate_policy",
        "description": "按校内政策规则逐条判定奖助学金/毕业/转专业的资格：返回可申请、不符合、需补充三类结果及依据。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {
                    "type": "object",
                    "description": "画像字段，如 {grade:2, avg_score:82, gpa_rank_pct:18, comprehensive_rank_pct:9, "
                                   "discipline:'无', poverty_certified:true, failed_courses:0}",
                },
                "question": {"type": "string", "description": "可选，自然语言描述（会抽取线索）"},
            },
            "required": ["profile"],
        },
    },
    {
        "name": "submit_repair_ticket",
        "description": "为后勤报修建单，返回工单号；信息不全时客户端应先追问再调用。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "location": {"type": "string", "description": "故障地点，如 3 号宿舍楼 502"},
                "category": {"type": "string", "description": "水电/网络/家具/空调/门锁/其他"},
                "description": {"type": "string", "description": "故障描述"},
                "contact": {"type": "string", "description": "联系电话（选填）"},
                "urgency": {"type": "string", "description": "一般 / 紧急"},
            },
            "required": ["location", "category", "description"],
        },
    },
    {
        "name": "query_ticket",
        "description": "按工单号查询报修进度与状态流转历史。",
        "inputSchema": {
            "type": "object",
            "properties": {"ticket_id": {"type": "string", "description": "形如 BX20261213-0001"}},
            "required": ["ticket_id"],
        },
    },
]


# ----------------------------------------------------------------------
# 工具实现：全部走本地模块，不联网
# ----------------------------------------------------------------------
def _ok(data):
    return {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
            "isError": False}


def _err(message):
    return {"content": [{"type": "text", "text": message}], "isError": True}


def tool_search_knowledge(args):
    from knowledge_base import get_kb
    kb = get_kb()
    top_k = int(args.get("top_k") or 5)
    hits = kb.search(args["query"], top_k=top_k)
    items = []
    for h in hits:
        items.append({
            "doc": getattr(h, "title", "") or getattr(h, "doc_id", ""),
            "doc_id": getattr(h, "doc_id", ""),
            "section": getattr(h, "section", ""),
            "chunk_id": getattr(h, "chunk_id", ""),
            "category": getattr(h, "category", ""),
            "score": round(float(getattr(h, "score", 0.0)), 3),
            "text": getattr(h, "text", str(h))[:400],
        })
    return {"query": args["query"], "count": len(items), "hits": items}


def tool_submit_repair_ticket(args):
    from backend import store
    rec = store.create_ticket(
        location=str(args["location"]).strip(),
        category=str(args["category"]).strip(),
        description=str(args["description"]).strip(),
        contact=str(args.get("contact") or "").strip(),
        urgency=str(args.get("urgency") or "一般"),
        source="mcp",
        owner_id="mcp:agentarts",
    )
    return {"ticket_id": rec.get("ticket_id"), "status": rec.get("status"),
            "created_at": rec.get("created_at")}


def tool_query_ticket(args):
    from backend import store
    t = store.get_ticket(str(args["ticket_id"]).strip().upper())
    if not t:
        return {"error": "工单不存在", "ticket_id": args["ticket_id"]}
    return t


HANDLERS = {
    "plan_service": plan_service,
    "search_knowledge": tool_search_knowledge,
    "evaluate_policy": tool_evaluate_policy,
    "submit_repair_ticket": tool_submit_repair_ticket,
    "query_ticket": tool_query_ticket,
}


# ----------------------------------------------------------------------
# JSON-RPC 分发
# ----------------------------------------------------------------------
def handle(req, *, readonly=False):
    method = req.get("method")
    rid = req.get("id")

    if method == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": PROTOCOL,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
        }}
    if method in ("notifications/initialized", "initialized"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": [t for t in TOOLS if not readonly or t["name"] in READ_ONLY]}}
    if method == "tools/call":
        params = req.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        fn = HANDLERS.get(name)
        if not fn or (readonly and name not in READ_ONLY):
            return {"jsonrpc": "2.0", "id": rid,
                    "error": {"code": -32601, "message": "未知工具 %s" % name}}
        try:
            return {"jsonrpc": "2.0", "id": rid, "result": _ok(fn(args))}
        except Exception:
            return {"jsonrpc": "2.0", "id": rid, "result": _err("工具执行失败，请核对参数")}
    return {"jsonrpc": "2.0", "id": rid,
            "error": {"code": -32601, "message": "未知方法 %s" % method}}


def serve_http(host: str = "127.0.0.1", port: int = 8095, readonly=True):
    """HTTP 模式：POST / 收一条或多条 JSON-RPC，返回 JSON（单条）或数组（批量）。"""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        server_version = "CampusMCP/1.0"

        def _send(self, code, payload):
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path.rstrip("/") in ("/health", ""):
                return self._send(200, {"status": "ok", "server": SERVER_INFO,
                                        "tools": [t["name"] for t in TOOLS if not readonly or t["name"] in READ_ONLY]})
            return self._send(404, {"error": "not found"})

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length > 1_000_000:
                return self._send(413, {"error": "payload too large"})
            try:
                data = json.loads(self.rfile.read(length).decode("utf-8"))
            except Exception as exc:
                return self._send(400, {"jsonrpc": "2.0", "id": None,
                                        "error": {"code": -32700, "message": "解析失败：%s" % exc}})
            batch = isinstance(data, list)
            out = []
            for req in (data if batch else [data]):
                resp = handle(req, readonly=readonly)
                if resp is not None:
                    out.append(resp)
            if not out:
                return self._send(202, {})
            return self._send(200, out if batch else out[0])

    httpd = ThreadingHTTPServer((host, port), Handler)
    print("[mcp] HTTP 模式已启动 http://%s:%s/  （POST JSON-RPC，GET /health 自检）" % (host, port),
          flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


def serve_stdio(readonly=False):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue
        resp = handle(req, readonly=readonly)
        if resp is None:
            continue
        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def main():
    parser = argparse.ArgumentParser(description="校园办事通 MCP 服务")
    parser.add_argument("--readonly", action="store_true", help="stdio 仅启用公开指南、办理引导和资格自查")
    parser.add_argument("--http", action="store_true", help="以 HTTP 方式启动（默认 stdio）")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8095)
    args = parser.parse_args()
    if args.http:
        serve_http(args.host, args.port)
    else:
        serve_stdio(args.readonly)


if __name__ == "__main__":
    main()
