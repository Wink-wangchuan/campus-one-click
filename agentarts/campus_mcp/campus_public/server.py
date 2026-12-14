"""AgentArts UVX 入口。仅依赖随包发布的公开问答和政策，不连接校内服务。"""
from typing import Literal
from mcp.server.fastmcp import FastMCP
from .lookup import CATALOG, lookup

server = FastMCP("campus-guide")


@server.tool()
def campus_faq(question: str) -> dict:
    """核对单项校园常见问题。仅传不含个人信息的简短问题。matched 为 false 时请检索部门指南。"""
    hit = lookup(question)
    return {"matched": bool(hit), **(hit or {})}


@server.tool()
def campus_aid(project: Literal["国家奖学金", "国家励志奖学金", "国家助学金", "生源地信用助学贷款"]) -> dict:
    """读取本专科单项资助的金额和依据。保留学段、适用范围与平均或上限含义。"""
    return {"project": project, **CATALOG["aid"][project]}


@server.tool()
def campus_lab_entry() -> dict:
    """需要实验室或机房预约时返回 LabWise 地址。普通教室和报修不使用此工具。"""
    return {"url": "https://lab.nebulark.me/", "service": "实验室机房预约",
            "instruction": "请到 LabWise 选择时段并提交，本次未创建预约。"}


def main():
    server.run(transport="stdio")
