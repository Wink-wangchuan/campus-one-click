"""短生命周期的本机 MCP stdio 客户端，应用只允许调用无副作用的工具。"""
import json
import subprocess
import sys
import threading
from pathlib import Path

_SLOTS = threading.BoundedSemaphore(4)
_ALLOWED = {"plan_service", "evaluate_policy", "search_knowledge"}


class ToolUnavailable(Exception):
    pass


def call_tool(name, arguments, timeout=4):
    if name not in _ALLOWED:
        raise ValueError("仅支持只读工具")
    if not _SLOTS.acquire(timeout=0.3):
        raise ToolUnavailable("工具繁忙")
    try:
        return _call(name, arguments, timeout)
    finally:
        _SLOTS.release()


def _call(name, arguments, timeout):
    def rpc(method, params, rid=None):
        msg = {"jsonrpc": "2.0", "method": method, "params": params}
        if rid is not None:
            msg["id"] = rid
        return json.dumps(msg, ensure_ascii=False) + "\n"

    # 单次会话，stdio 按行顺序执行。只和同版本、同步处理消息的本地服务通信。
    request = rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                   "clientInfo": {"name": "campus-workflow", "version": "1.0"}}, 1)
    request += rpc("notifications/initialized", {})
    request += rpc("tools/call", {"name": name, "arguments": arguments}, 2)
    path = Path(__file__).with_name("mcp_server.py")
    try:
        proc = subprocess.run([sys.executable, "-B", "-X", "utf8", str(path), "--readonly"],
                              cwd=path.parent, input=request, encoding="utf-8", capture_output=True,
                              timeout=timeout, check=True)
        init, response = [json.loads(line) for line in proc.stdout.splitlines()]
        if init["id"] != 1 or init["result"]["protocolVersion"] != "2024-11-05" or response["id"] != 2:
            raise ValueError("会话协议不匹配")
        result = response["result"]
        if result.get("isError"):
            raise ValueError("工具调用失败")
        data = json.loads(result["content"][0]["text"])
        if not isinstance(data, dict):
            raise ValueError("工具输出无效")
        return data
    except (OSError, subprocess.SubprocessError, TypeError, KeyError, ValueError, IndexError) as exc:
        raise ToolUnavailable("本地 MCP 工具暂不可用") from exc
