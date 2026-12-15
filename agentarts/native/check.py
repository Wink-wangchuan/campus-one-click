"""离线核对控制台导出的速查工作流。只读取节点，不复制资源配置。"""

import argparse
import json
from pathlib import Path


def check(flow):
    by_id = {n["id"]: n for n in flow["nodes"]}
    tools = {
        "node_mcp_lab": ("campus_lab_entry", []),
        "node_mcp_aid": ("campus_aid", ["project"]),
        "node_mcp_faq": ("campus_faq", ["question"]),
    }
    if {i for i, n in by_id.items() if n["type"] == "Mcp"} != set(tools):
        raise ValueError("MCP 节点集合不符")
    folder = Path(__file__).resolve().parent
    for ident, (name, fields) in tools.items():
        node = by_id[ident]
        config = node["configs"]
        if config["name"] != "campus-guide" or config["tool_name"] != name:
            raise ValueError(f"{ident} 未绑定指定工具")
        args = node.get("inputs") or []
        if [a["name"] for a in args] != fields:
            raise ValueError(f"{name} 入参不符")
        for param in args:
            value = param["value"]
            ref = value["content"]
            if (
                value["type"] != "ref"
                or ref["ref_node_id"] != "node_public"
                or ref["ref_var_name"] != param["name"]
            ):
                raise ValueError(f"{name} 入参必须使用白名单标准值")
        result = by_id["node_answer_" + ident]["configs"]["code"]
        if result.strip() != (folder / "result.py").read_text(encoding="utf8").strip():
            raise ValueError(f"{name} 的校验代码已变更")
    if (
        by_id["node_public"]["configs"]["code"].strip()
        != (folder / "route.py").read_text(encoding="utf8").strip()
    ):
        raise ValueError("分流代码已变更")
    edges = {(e["source"], e["target"], e.get("branch") or "") for e in flow["edges"]}
    for branch, target in zip(
        ("if", "elseIf-1", "elseIf-2", "default"), (*tools, "node_miss")
    ):
        if ("node_route", target, branch) not in edges:
            raise ValueError(f"分流条件不符 {target}")
    if ("node_confirm", "node_kr", "if") not in edges:
        raise ValueError("缺少知识检索分支")
    return len(by_id), len(edges)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    with args.source.open(encoding="utf-8-sig") as src:
        items = [
            o["dsl"]
            for line in src
            if line.strip()
            for o in [json.loads(line)]
            if o.get("resource_type") == "workflow"
            and o.get("resource_name") == "校园指南速查"
        ]
    if len(items) != 1:
        parser.error("请选择包含一条校园指南速查的工作流导出文件")
    nodes, edges = check(items[0])
    print(f"校验通过，共 {nodes} 个节点、{edges} 条连线")
