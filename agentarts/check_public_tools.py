"""通过 UVX 从 AgentArts 安装配置启动只读工具，检查 stdio 协议和结果。"""
import json
import os
import subprocess
from pathlib import Path


def main():
    path = Path(__file__).with_name("campus_mcp") / "agentarts.json"
    config = json.loads(path.read_text(encoding="utf-8"))["mcpServers"]["campus-guide"]
    grant = ("每人每学期", "特困 2350 元", "困难 1850 元", "一般困难 1400 元")
    checks = [
        ("campus_aid", {"project": "国家助学金"}, grant),
        ("campus_faq", {"question": "国家助学金分几档，分别是多少钱"}, grant),
        ("campus_aid", {"project": "国家奖学金"}, ("10000",)),
        ("campus_aid", {"project": "国家励志奖学金"}, ("6000",)),
        ("campus_faq", {"question": "图书馆几点开门？"}, ("8:00-22:00",)),
        ("campus_aid", {"project": "生源地信用助学贷款"}, ("20000",)),
        ("campus_lab_entry", {}, ("https://lab.nebulark.me/",)),
        ("campus_faq", {"question": "今年国庆图书馆开吗"}, ('"matched": false',)),
    ]
    requests = [
        ("initialize", dict(protocolVersion="2025-03-26", capabilities={},
                            clientInfo={"name": "campus-qa", "version": "1"})),
        ("notifications/initialized", {}),
        ("tools/list", {}),
    ] + [("tools/call", dict(name=name, arguments=args)) for name, args, _ in checks]
    messages = []
    for index, (method, params) in enumerate(requests):
        message = dict(jsonrpc="2.0", method=method, params=params)
        if method != "notifications/initialized":
            message["id"] = index
        messages.append(json.dumps(message))

    # 此版本逐行同步处理，读到 EOF 后退出。超时覆盖安装、初始化和调用。
    try:
        proc = subprocess.run([config["command"], *config["args"]], encoding="utf-8",
                              env=dict(os.environ, PYTHONUTF8="1", UV_NO_CACHE="1",
                                       UV_NO_INDEX="1", UV_PYTHON_DOWNLOADS="never"),
                              input="\n".join(messages) + "\n", stdout=subprocess.PIPE,
                              check=True, timeout=60)
    except FileNotFoundError:
        raise SystemExit("本机未找到 uvx，请检查 uv 安装与 PATH。")
    except subprocess.TimeoutExpired:
        raise SystemExit("60 秒内未完成安装或调用，请检查安装地址、网络和进程日志。")
    except subprocess.CalledProcessError as exc:
        raise SystemExit(f"uvx 或 MCP 进程退出，返回码 {exc.returncode}，请检查上方 stderr。")
    results = {}
    for line in proc.stdout.splitlines():
        reply = json.loads(line)
        assert reply["id"] not in results and "result" in reply, reply
        results[reply["id"]] = reply["result"]
    assert set(results) == set(range(len(messages))) - {1}, results.keys()
    info = results[0]["serverInfo"]
    assert info["name"] == "campus-guide"
    assert f"campus_guide_mcp-{info['version']}-" in config["args"][-2], info
    print(info["name"], info["version"], results[0]["protocolVersion"])
    assert "protocolVersion" in results[0]
    assert {t["name"] for t in results[2]["tools"]} == {name for name, _, _ in checks}
    for index, (name, args, expected) in enumerate(checks, 3):
        result = results[index]
        assert not result.get("isError"), name
        value = json.loads(result["content"][0]["text"])
        assert all(item in json.dumps(value, ensure_ascii=False) for item in expected), (name, value)
        print(name, args, "OK")


if __name__ == "__main__":
    main()
