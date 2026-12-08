# -*- coding: utf-8 -*-
"""
agents.py —— 多智能体（主控 + 子智能体）
================================================================
【这个文件干什么】
赛题2 官方模板的"应用技术"里要求写清"场景识别 → Agent架构设计 → 技能编排 →
调试优化 → 部署上线"这条闭环。本文件对应其中两块：
  * Agent架构设计：主控智能体 + 三个业务子智能体（教务 / 学工 / 后勤）
  * 技能编排：每个子智能体挂一条工作流（workflow.py），后勤子智能体还挂工单插件

【为什么用多智能体而不是一个万能智能体】
  1) 知识边界清晰：教务助手只查教务库，减少答非所问；
  2) 提示词更专注：每个子智能体有自己的角色设定和语气；
  3) 可扩展：新增"就业助手"只要加一份知识库 + 一个子智能体，不动主控逻辑。
这对应官方最佳实践《搭建茶叶销售多智能体应用》《搭建手机银行助手多智能体应用》的思路。

【主控怎么路由】
主控智能体（RouterAgent）先判断意图，再算"哪个子智能体的知识库对这个问题的匹配度最高"，
选最高分的那个去回答；如果问题明显是报修/查工单，则直接交给后勤助手（插件在它那里）。
================================================================
"""

from dataclasses import dataclass, field

from knowledge_base import get_kb
from observability import Tracer
from workflow import build_workflow, detect_intent


# ----------------------------------------------------------------------
# 一、子智能体
# ----------------------------------------------------------------------
@dataclass
class SubAgent:
    """
    一个子智能体。字段说明：
      name        —— 智能体标识（英文，接口里返回这个）
      display     —— 显示名（前端展示用）
      categories  —— 负责的知识库分类（检索时按这些分类过滤）
      persona     —— 系统提示词（角色设定，官方叫"人设与回复逻辑"）
    """
    name: str
    display: str
    categories: list
    persona: str
    workflow: object = None
    handled: int = 0          # 处理过的请求数（观测用）

    def handle(self, question: str, tracer: Tracer, contact: str = "",
               image_path: str = "", profile: dict = None, repair: dict = None) -> dict:
        """
        让这个子智能体处理一次提问：跑它自己的工作流。
        参数 image_path / profile 是可选的：
          * 带 image_path  -> 走"拍照报修"链路（图像理解节点）；
          * 带 profile     -> 走"决策"链路（政策规则引擎），前端表单会用到。
        """
        state = {
            "question": question,
            "contact": contact,
            "agent": self.display,
            "agent_categories": self.categories,
            "system_prompt": self.persona,
            "image_path": image_path or "",
            "profile": profile or None,
            "repair": repair,
        }
        self.workflow.run(state, tracer)
        self.handled += 1
        return state["result"]


# ----------------------------------------------------------------------
# 二、三个业务子智能体的定义
# ----------------------------------------------------------------------
def sub_agent_manifest() -> list:
    """
    子智能体清单（给界面用，不构建工作流）。
    为什么单独写一份：build_sub_agents() 会真的把 5 份工作流建起来（含知识库索引），
    界面只是要"列个名单"，没必要为此付这份开销。
    这份清单必须和 build_sub_agents() 保持一致——加/改子智能体时两处一起改。
    """
    return [
        {"key": "academic", "name": "教务助手", "categories": ["教务"],
         "description": "选课、退课、考试、成绩、学籍、毕业审核"},
        {"key": "student_affairs", "name": "学工助手", "categories": ["学工"],
         "description": "奖学金、助学金、助学贷款、请假、社团、心理支持"},
        {"key": "logistics", "name": "后勤助手", "categories": ["后勤", "图书馆", "校园卡"],
         "description": "宿舍报修、食堂、图书馆、校园卡、网络"},
        {"key": "intake", "name": "受理助手", "categories": ["后勤"],
         "description": "看照片判故障类型与紧急度，先给自助方案再建单；不确定就先问人"},
        {"key": "decision", "name": "决策助手", "categories": ["学工", "教务"],
         "description": "资助与办事资格判定：能申请哪些、差什么、要什么材料"},
    ]


def build_sub_agents() -> dict:
    """创建三个子智能体（每个都挂一份同样的工作流，但知识库分类和提示词不同）。"""
    common = ("你是广州城建职业学院『校园办事通』助手，面向在校学生。"
              "回答要求：1) 只依据提供的资料回答，资料里没有就说没有；"
              "2) 语言简洁口语化，不要用『作为AI』这类话；3) 涉及金额、时间、地点必须与资料一致。")

    return {
        "academic": SubAgent(
            name="academic", display="教务助手", categories=["教务"],
            persona=common + "你负责教务相关事务：选课、退课、考试、成绩、学籍、毕业审核。",
            workflow=build_workflow(),
        ),
        "student_affairs": SubAgent(
            name="student_affairs", display="学工助手", categories=["学工"],
            persona=common + "你负责学生事务：奖学金、助学金、助学贷款、请假、社团、心理支持。",
            workflow=build_workflow(),
        ),
        "logistics": SubAgent(
            name="logistics", display="后勤助手", categories=["后勤", "图书馆", "校园卡"],
            persona=common + "你负责后勤与生活服务：宿舍、报修、食堂、图书馆、校园卡、网络。"
                              "如果用户要报修或查工单，你会调用相应工具帮他办理。",
            workflow=build_workflow(),
        ),
        # ↓↓↓ 以下两个是"能看 / 能算"新增的子智能体 ↓↓↓
        "intake": SubAgent(
            name="intake", display="受理助手", categories=["后勤"],
            persona=common + "你负责受理设施故障：根据照片识别故障类型与紧急程度，"
                              "先给自助解决办法，再帮用户提交报修工单并跟踪进度。"
                              "识别不确定时必须先向用户确认，不要自行建单。",
            workflow=build_workflow(),
        ),
        "decision": SubAgent(
            name="decision", display="决策助手", categories=["学工", "教务"],
            persona=common + "你负责资助与办事资格判定：根据学生的年级、成绩、排名、"
                              "困难认定等具体情况，判定能申请哪几项资助、还差什么条件、"
                              "需要准备哪些材料、什么时候截止。每条结论都必须附政策出处，"
                              "并说明最终以学校官方认定为准。",
            workflow=build_workflow(),
        ),
    }


# ----------------------------------------------------------------------
# 三、主控智能体
# ----------------------------------------------------------------------
@dataclass
class RouterAgent:
    """
    主控智能体：负责"分发"而不是"回答"。
    路由策略（两级）：
      第一级 —— 意图：报修/查工单 直接给后勤（那里有插件）；
      第二级 —— 匹配度：其余问题按知识库匹配度选子智能体。
    这种"先规则后打分"的策略是刻意的：规则准的部分用规则（快、省 token），
    剩下的用检索打分兜底（泛化）。
    """
    agents: dict = field(default_factory=dict)

    def route(self, question: str, image_path: str = "") -> tuple:
        """返回 (选中的子智能体, 路由说明)。路由说明会写进观测数据，便于复盘。"""
        # 带照片 → 直接交给受理助手（"能看"链路）
        if image_path:
            return self.agents["intake"], "带照片 → 受理助手（图像理解 + 工单）"

        info = detect_intent(question)
        if info["intent"] in ("repair", "query_ticket"):
            return self.agents["logistics"], f"意图={info['intent']} → 后勤助手（工单插件）"
        if info["intent"] == "decision":
            return self.agents["decision"], "决策类问题 → 决策助手（政策规则引擎）"

        kb = get_kb()
        best_agent, best_score = None, 0.0
        for a in self.agents.values():
            for c in a.categories:
                r = kb.hit_test(question, category=c)
                if r["score"] > best_score:
                    best_agent, best_score = a, r["score"]
        if best_agent is None:
            # 谁都不匹配 → 交给后勤助手兜底（它的兜底节点会给出转人工话术）
            return self.agents["logistics"], "无匹配分类 → 后勤助手兜底"
        return best_agent, f"知识库匹配度最高（{best_score:.2f}）"

    def answer(self, question: str, contact: str = "",
               image_path: str = "", profile: dict = None, repair: dict = None) -> dict:
        """
        处理一次提问，返回结构化结果。整个过程的每一步都会写进 trace：
          trace_id / agent / branch / hit / tools / 耗时 / token / 成本 / spans
        这个返回结构就是给前端和评估器用的统一契约。

        可选参数：
          image_path —— 上传的照片路径（走"拍照报修"链路）
          profile    —— 结构化个人画像（走"决策"链路；前端表单/接口传值）
        """
        tracer = Tracer(question)
        with tracer.span("主控路由"):
            agent, why = self.route(question, image_path=image_path)
            tracer.agent = agent.display
            if tracer.spans:
                tracer.spans[-1]["attrs"]["route_reason"] = why

        with tracer.span("子智能体处理", agent=agent.display):
            result = agent.handle(question, tracer, contact=contact,
                                  image_path=image_path, profile=profile, repair=repair)

        tracer.branch = result.get("branch", "")
        tracer.hit = bool(result.get("hit"))
        if repair is None:
            tracer.record()

        # 决策结果里带有用户画像，返回给调用方时把画像字段摘掉（只返回判定结论）——
        # 前端本来就有这些值，没必要再回传一遍，少一次数据流动就少一处泄漏风险。
        decision = result.get("_decision")
        if decision:
            decision = {k: v for k, v in decision.items() if k != "profile"}

        # trace_record：把观测数据原样带出去，供"真实后端"（backend/service.py）落库。
        # 为什么不让观测器自己写库：观测器要能在纯演示环境下只写文件，
        # "要不要入库"应该由部署形态决定，而不是由观测器写死。
        trace_record = tracer.to_dict()

        return {
            "trace_id": tracer.trace_id,
            "agent": agent.display,
            "route_reason": why,
            "answer": result.get("answer", ""),
            "sources": result.get("sources", []),
            "ticket": result.get("ticket"),
            "branch": result.get("branch", ""),
            "hit": result.get("hit", False),
            "tools": tracer.tools,          # 本次请求实际调用过的工具（供评估器核查）
            "vision": result.get("_vision"),        # 图像理解结果（拍照报修时才有）
            "decision": decision,                   # 决策结论（决策类请求才有）
            "trace_question": tracer.question,      # 日志里记录的问题文本（可能已脱敏）
            "trace_masked": tracer.question_masked, # 是否做了脱敏
            "context": result.get("_context", ""),            # 内部：本次检索到的资料
            "tool_outputs": result.get("_tool_outputs", []),  # 内部：工具返回内容
            "latency_ms": tracer.to_dict()["total_ms"],
            "spans": tracer.spans,
            "trace_record": trace_record,   # 完整观测记录（后端据此落库）
        }


def build_router() -> RouterAgent:
    """工厂函数：组装主控 + 子智能体。"""
    return RouterAgent(agents=build_sub_agents())
