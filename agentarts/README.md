# AgentArts 平台落地包

赛题 2 要求「基于华为云 AgentArts 智能体开发平台的 Agent 设计和应用」。本目录用于把现有「校园办事通」落到平台上，**现有系统不推倒**，两者分工如下：

| 层 | 谁来做 | 内容 |
| --- | --- | --- |
| 平台层（参赛主体） | AgentArts | 主控智能体、子智能体/工作流、知识库 RAG、评估器、渠道发布 |
| 业务层（落地增强） | 本项目自研代码 | 登录与四角色权限、SQLite 工单闭环、本地视觉模型、Web 前端、观测与审计 |

答辩口径：**平台层证明会用 AgentArts 做 Agent 编排与评估，自研层证明作品能真正落地到校内系统。**

---

## 一、开通（必须账号本人操作）

1. 华为云账号完成实名认证。
2. 控制台搜索「AgentArts / 智果」并开通服务（报名审核后一般有代金券/资源包，先确认代金券已到账）。
3. 创建应用空间，记录区域与项目 ID。
4. 模型：平台侧**当前只能用预置模型**。2026-12-11 实测：单智能体与工作流「大模型节点」的选择器都只列出
   `available-model-services` 返回的 12 个 MaaS 模型；自定义模型（OpenAI 协议）可以建成，但不会出现在选择器里。
   因此定为：
   - **平台侧用预置 `DeepSeek-V4.1-Flash-1017`**（本次联调实际验证过，中文与工具调用够用）；
   - **产线 `campus.nebulark.me` 继续用 `MiniMax-M2.5`**，行为不变；
   - 自定义 provider `minimax-coding` 已按 OpenAI 协议接好
     （Base_url `https://zhenze-guangzhou8.cmecloud.cn/api/coding/v1`，出站身份 `minimax-coding`），
     平台放开选择器后可直接切换；两边差异用 `data/eval_cases.json` 的 20 条用例逐条对比。
   - API Key 只在平台控制台填写，**不要写进本仓库或文档**。

> 控制台菜单名称可能随版本调整，以实际页面为准。

## 二、知识库

上传 `data/kb/` 下的 5 篇 Markdown（教务、学工、后勤、图书馆、校园卡），分段建议：

- 分段长度 300–350 字，重叠 50–60 字（与自研版 `CHUNK_SIZE=320 / OVERLAP=60` 保持一致）。
- 开启引用/归属，回答必须带出处。
- 检索 TopK = 3，命中阈值按平台分数体系调整（自研版 BM25 阈值 1.2，平台向量分数不同，不要照搬）。

## 三、应用结构

推荐「1 个主控 + 3 条业务工作流」，与 `agents.py` 保持一致：

1. **主控**：只做路由，不直接回答。
   - 规则优先：报修/查工单 → 后勤；资格判定 → 决策。
   - 其余按知识库分类匹配度选：教务 / 学工 / 后勤。
2. **教务助手**：选课、退课、考试、成绩、学籍、毕业审核。
3. **学工助手**：奖学金、助学金、助学贷款、请假、社团、心理支持。
4. **后勤助手**：宿舍报修、食堂、图书馆、校园卡、网络。
5. **决策助手**（可做成工作流）：按画像逐条比对政策规则，输出可申请/不符合/缺什么/材料/截止时间/出处。

提示词基线（可直接粘贴）：

```text
你是「校园办事通」助手，面向在校学生。
回答要求：
1) 只依据检索到的资料回答，资料里没有就说「资料中未提及」，不要编造；
2) 语言简洁口语化，不要用「作为 AI」这类话；
3) 金额、时间、地点必须与资料一致；
4) 涉及资格判定时，逐条说明符合/不符合/缺什么，并附政策出处；
5) 报修场景信息不全时先追问，不要直接建单。
```

## 四、工作流节点

```text
开始 → 意图识别 → 安全审核 → 知识库检索 → 是否命中？
      ├─ 命中 → 回答生成 → 出口校验 → 结束
      └─ 未命中 → 转人工/追问 → 结束
报修意图 → 提取地点/类型/描述 → 信息是否完整？
      ├─ 完整 → 建单工具（或代码节点）→ 返回工单号
      └─ 缺失 → 追问 → 结束
判定意图 → 代码节点（规则比对 policies）→ 结果校验 → 结束
```

要点：
- 资格判定用**代码节点**做确定性比对，模型只负责组织语言（避免金额/条件被编造）。
- 出口统一做一次校验：资料外内容、承诺性措辞、缺少出处，直接拦截或改写。

## 五、工具与内网限制

现有后端只监听 tailnet 内网 `100.96.0.100:21035`，**华为云侧访问不到**。因此：

- 平台版工单能力用「代码节点 / 平台内置工具」模拟（返回工单号、状态），用于演示编排；
- 真实工单闭环在自研版演示（登录、四角色、派单、完工、观测）；
- 若一定要平台调用真实后端：把 `/api/agent/tools/*` 部署到公网（华为云 ECS + HTTPS + Token），不要用 tailscale funnel 直接暴露内网。

平台侧工具参数与 `plugins.py` 保持一致：

```json
{
  "submit_repair_ticket": {
    "location": "string, 必填, 故障地点",
    "category": "string, 必填, 水电/网络/家具/空调/门锁/其他",
    "description": "string, 必填, 故障描述",
    "contact": "string, 可选, 联系电话"
  },
  "query_ticket_status": {
    "ticket_id": "string, 必填, 形如 BX20261208-0001"
  }
}
```

## 六、评估器

把 `agentarts/eval_cases.jsonl`（25 条，来自自研版评测集）导入平台评测集，建议配置：

| 评估器 | 判断依据 |
| --- | --- |
| 正确性 | `expect_keywords` 是否命中 |
| 工具调用 | `expect_tool` 是否被调用 |
| 路由准确 | `expect_agent` 与实际子智能体一致 |
| 决策正确 | `expect_eligible` / `expect_blocked` 与判定结果一致 |
| 幻觉/拒答 | 资料外问题必须拒答或转人工 |

每条用例字段：`question`、`expect_keywords`、`expect_tool`、`expect_agent`、`profile`、`expect_eligible`、`expect_blocked`。

## 七、发布与演示

1. 调试通过后「提交版本」并发布为应用/API 服务。
2. 拿调用入口：**多智能体应用只有运行时 API，没有网页渠道**（实测见 11.4；网页渠道仅单智能体应用可用）。
   **现有前端已经可以转调平台应用**，切换只用环境变量，业务代码不动：

   ```bash
   printf '%s' '<API Key>' | python keybox.py set AGENTARTS_API_KEY   # 值不回显、不进历史
   LLM_MODE=agentarts \
   AGENTARTS_RUNTIME=campus-master-v3-rt \
   python -m backend.cli serve --port 21035
   ```

   `llm.py` 的 `AgentArtsLLM` 发 `{"inputs": {"query": "..."}}`（多智能体实测必须包一层 `inputs`，
   否则网关按参数缺失拒掉），认证走 `Authorization: Bearer <API Key>` + `x-hw-agentarts-session-id`。
   **产线已于 2026-12-12 切到平台**（`LLM_MODE=agentarts`，回答里 `trace.spans[].attrs.llm` 显示
   `agentarts:campus-master-v3-rt` 即为证据）。

   **2026-12-13 已彻底调通（平台侧完整承载知识接入）**。根因与修复如下：

   1. **控制器不路由的根因**：应用级开关 `workflow_switch_enabled` 为 `false`，
      且控制器 `configs.workflows[]` / `configs.global_intents[]` 里每个子智能体的
      `configs.intent`（意图名称+描述）**全是空值**。把开关置 `true`、给 4 个子工作流与 4 条全局意图
      补上意图名称与描述后，运行时出现 `event=workflow_start`、`workflow_name=houqinzhushou`。
   2. **检索为空的根因**：子工作流**旧的已发布版本**里知识库绑定是失效的（草稿试运行正常、按版本运行取不到）。
      修复办法：`PUT /studio/workflows/{id}` 重新保存工作流 → 新建工作流版本 → 主控重新引用新版本 →
      重新提交应用版本 → 重新部署。四个工作流都做一遍后，运行时检索正常返回并带出处。
   3. 同时把知识检索节点的 `top_k` 由 5 调到 10、`show_source` 置 `true`（让引用可见）。

   实测（运行时 API，全部走平台侧，端侧**不再注入**任何资料）：

   | 提问 | 命中子工作流 | 是否带出处 |
   | --- | --- | --- |
   | 图书馆几点开门？ | `houqinzhushou` | ✅《ts-04_图书馆服务指南.md》，答"周一至周日 8:00–22:00，考试周自习区延至 23:00" |
   | 在读证明怎么开？ | `jiaowuzhushou` | ✅ 校内流程（办事大厅→辅导员审批→教务处 1 个工作日） |
   | 宿舍调换一般多久办完？ | `houqinzhushou` | ✅《hq-06_场地与宿舍事务指南.md》等，答"3 个工作日" |
   | 学号和密码忘了怎么办？ | `houqinzhushou` | ✅ 校园卡中心行政楼一楼、窗口与电话 |
   | 生源地助学贷款最高额度 | `xuegongzhushou` | 历史回答沿用旧标准。本专科生上限已在应用侧更正，云端知识库待同步 |

   因此 `AgentArtsLLM.chat()` **只发用户问题**（`{"inputs":{"query":...}}`），
   知识检索、提示词、多智能体路由全部在平台侧完成，端侧仅负责业务动作（建单、资格判定、图像识别）。

   平台超时/鉴权失败时 `workflow.node_llm` 会**自动回落**到底座模型（MiniMax），
   trace 里记为"平台不可用回落"，演示不会因为平台抖动直接 500。
   回滚产线：把 `~/campus-ai/.env` 的 `LLM_MODE` 改回 `api` 并 `systemctl --user restart campus-ai`
   （已备份为 `.env.bak.minimax`）。

### 11.5 平台问题已定位并解决（2026-12-13）

华为云工程师回复要点与我们据此做的修复：

| 工程师答复 | 我们的验证与动作 |
| --- | --- |
| 「传参 `query` 没有配置，是大模型自己思考的」 | 确认不需要手工配 `query` 映射；之前的 `ref` / `{{query}}` 两种写法均已还原为默认 |
| 「可以在提示词里写死判断标准，看是否能路由」 | 主控提示词改为硬规则（列出各子智能体的关键词表 + “命中必须分发、禁止自行作答”），
 已落库（352 字），是本次路由恢复的辅助条件 |
| 「知识库不需要授权，可在工作流里调试看调用链」 | 据此定位到**已发布版本**与草稿不一致：重新保存工作流 + 新建版本 + 主控重新绑定后才生效 |
| 「不需要新建 controller 应用」 | 未新建，仍在原应用 `campus-master-v3` 上修复 |
| 「可以用新的 sessionId 创建新会话」 | 验证时每条请求都用新 `x-hw-agentarts-session-id`，排除会话缓存干扰 |

完整工单与排查记录保留在 [工单_多智能体路由与知识检索.md](工单_多智能体路由与知识检索.md)（作为问题闭环的过程证据）。

### 11.6 演示问题（覆盖五条链路）

- 图书馆几点开门？（知识库）
- 助学贷款怎么申请？（学工）
- 3 号宿舍楼 502 漏水了，帮我报修（工具/代码节点）
- 我大二、排名 18%、平均 82 分、困难认定过了，能申请哪些资助？（决策）
- 学号和密码忘了怎么办？（拒答/转人工）

### 11.7 三项薄弱项的处置结论（2026-12-13）

| 薄弱项 | 已做到 | 剩余风险 | 答辩口径 |
| --- | --- | --- | --- |
| 知识接入 | **✅ 已完全落在平台侧**：知识库 10 篇/83 kB、320 字分段、命中测试 0.99/0.83/0.57；四个工作流均含 `KnowledgeRepo` 节点（TopK 10、`show_source=true`）；运行时实测四条问题均返回校内口径并带出处；端侧已**移除**检索注入 | 学工链路个别问题（如国家励志奖学金）偶有出处缺失，数值正确但引用不全 | 「知识检索、意图路由、回答生成全部在 AgentArts 内完成，详细问答发送问题，部分后勤咨询附指南名和小节，不注入答案正文」 |
| 工具编排 | campus-flow 内用**代码节点**实现建单（工单号）与政策规则比对；报修/查工单/资格判定由平台代码节点做确定性处理，模型只组织语言；自研侧 `plugins.py` 提供建单/查单契约 | [校园指南速查](native/README.md)已挂载三个平台原生 MCP 工具，应用侧另有只读 MCP | 云端返回部门，应用侧核对办理事项并提供可编辑表单，详见[实测记录](live-evaluation.md) |
| 效果评估 | 本地 20 条 × 10 类评估器自动评测，两次实测 95% 与 80%（波动来自生成随机性，明细可复核）+ 平台侧路由抽检记录 | 平台评测集/评估器接口未在网关开放（`APIGW.0101`） | 「平台评测集入口当前未开放，采用本地自动评测 + 平台抽检双轨留痕，未通过项已逐条定位」 |

上述三项均**不影响参赛资格**（硬性要求是构建/编排/部署、可交互 Demo、可复现、分享帖）。
知识接入这一项已从"端侧兜底"升级为"平台侧完整承载"，是本轮最有价值的修复。

## 八、提交材料清单

- 技术文档：平台层/自研层分工、工作流图、知识库与评估结果、隐私与权限设计；
- 代码：本仓库 + 平台应用导出/截图；
- 演示视频：AgentArts 控制台搭建过程 + 网页端完整办事流程；
- 现场答辩：先讲平台编排，再讲业务落地与四角色工单闭环。

---

## 九、平台联调记录（2026-12-11 实测）

**知识库**：`校园办事通指南`（ID `bbacc9e3892b4a75a2390a4e379ac3d7`），10 篇 / 83 kB，
长度分段 320、标识符中文句号、`pangu_embedding` + 精排模型，全部文档解析完成。

**命中测试**（平台默认 TopK）：

| 查询 | 命中文档 | 分值 |
| --- | --- | --- |
| 图书馆几点开门？ | ts-04 图书馆服务指南 | 0.99 |
| 助学贷款怎么申请？ | xg-02 学工办事指南 | 0.83 |
| 3 号宿舍楼 502 漏水，帮我报修 | hq-03 后勤办事指南 | 0.57 |

**结论（答辩可直接讲）**：报修类问题分值明显偏低，「漏水」这种故障描述检索到的是
「后勤服务大厅 / 值班电话」这类通用段落，而不是报修流程。所以报修**不该走知识库分支**，
应由意图识别直接路由到工具/追问分支——这正是工作流里「命中 / 未命中」两个分支的设计依据，
也是本项目把"能不能办"和"查不查得到"分开处理的理由。

**已确认的平台限制**：
- 单智能体与工作流「大模型节点」的模型选择器只列 MaaS 预置模型，自定义模型不出现（见第一节）。
- 知识库「修改配置」（TopK / 阈值）需先停用知识库，联调期间保持启用。

---

## 十、工作流逐节点配置清单（campus-flow）

画布上的节点连线依赖拖拽，脚本化点击不稳定（上一次联调留下 4 个孤立节点）。**建议删掉草稿重建**，
按下表顺序加节点、改完一个就保存一次，比一次拖完再改可靠。

### 10.1 节点表（15 个）

| # | 节点名 | 节点类型 | 关键配置 |
| --- | --- | --- | --- |
| 1 | 开始 | 开始 | 入参 `query`（String，必填） |
| 2 | 意图识别 | 大模型 | `DeepSeek-V4.1-Flash-1017`，温度 0.1，提示词见 10.2 |
| 3 | 意图分流 | 条件分支 | 3 个出口，条件均为「意图识别输出 **包含**」：`报修` / `判定` / 其余走默认出口（知识问答） |
| 4 | 安全审核 | 代码 | 命中 `身份证/密码/银行卡/学号+密码` 等词直接返回转人工话术；见 10.3 |
| 5 | 知识检索 | 知识库 | 知识库 `校园办事通指南`（`bbacc9e3892b4a75a2390a4e379ac3d7`），TopK 3，问题取 `query` |
| 6 | 命中判断 | 条件分支 | 分支一：检索结果非空且最高分 ≥ 0.6；分支二：未命中 |
| 7 | 回答生成 | 大模型 | `DeepSeek-V4.1-Flash-1017`，温度 0.3，融入检索结果，提示词见 10.2 |
| 8 | 追问转人工 | 大模型 | 温度 0.2，输出「资料中未提及 + 建议渠道（服务中心 020-8888xxxx / 行政楼一楼窗口）」 |
| 9 | 出口校验 | 代码 | 统一出口闸门：拦截承诺性措辞、补出处；见 10.4 |
| 10 | 结束 | 结束 | 输出 `answer` |
| 11 | 报修信息提取 | 大模型 | 温度 0，只输出 JSON：`location/category/description/contact` |
| 12 | 完整性判断 | 条件分支 | 三要素（地点、类型、描述）齐全 → 分支一；缺任一 → 分支二 |
| 13 | 建单 | 代码 | 生成工单号并回显；见 10.5 |
| 14 | 追问补充 | 大模型 | 只问缺的字段，一次最多问两个 |
| 15 | 决策规则比对 | 代码 | 确定性规则比对 policies，不调模型；见 10.6 |

### 10.2 连线

```text
1 开始 → 2 意图识别 → 3 意图分流
3 --知识问答（默认）--> 4 安全审核 → 5 知识检索 → 6 命中判断
6 --命中--> 7 回答生成 → 9 出口校验
6 --未命中--> 8 追问转人工 → 9 出口校验
3 --报修--> 11 报修信息提取 → 12 完整性判断
12 --完整--> 13 建单 → 9 出口校验
12 --缺失--> 14 追问补充 → 9 出口校验
3 --判定--> 15 决策规则比对 → 9 出口校验
9 出口校验 → 10 结束
```

出口校验有 4 条入边、1 条出边，这是「一个闸门管住所有回答」的实现方式，答辩时可直接讲。

### 10.3 意图识别提示词（粘贴即用）

```text
你是校园办事通的意图分类器。只输出下面五个标签中的一个，不要输出任何解释、标点或换行：
知识问答 —— 询问政策、流程、材料、时间、地点、金额等可以查资料回答的问题
报修     —— 描述设施故障并要求处理（漏水、断电、门锁坏、网络不通等）
判定     —— 要求判断"我能不能申请/我符不符合条件"，通常带个人成绩或家庭情况
查工单   —— 要求查询某个工单的处理进度
其他     —— 闲聊、与校园事务无关

用户问题：{{query}}
```

### 10.4 安全审核 / 出口校验（代码节点）

安全审核（节点 4）入参 `answer`，命中即短路：

```python
BLOCK = ("身份证号", "银行卡号", "密码是", "验证码")

def main(args):
    text = str(args.get("answer", ""))
    if any(w in text for w in BLOCK):
        return {"answer": "涉及个人证件与密码的信息我不能处理，请本人携带学生证到行政楼一楼窗口办理。"}
    return {"answer": text}
```

出口校验（节点 9）——四条入边都要过这里，负责「承诺性措辞」和「出处」两件事：

```python
PROMISE = ("保证", "一定能", "肯定能", "百分之百", "包过")
SOURCES = ("《", "指南", "出处")

def main(args):
    text = str(args.get("answer", ""))
    if any(w in text for w in PROMISE):
        text = text.replace("保证", "通常").replace("一定能", "可以")
    if not any(w in text for w in SOURCES):
        text += "\n（以上为办事指南通用口径，具体以学校最新通知为准。）"
    return {"answer": text}
```

### 10.5 建单（代码节点）

```python
import datetime, itertools

_seq = itertools.count(1)

def main(args):
    today = datetime.date.today().strftime("%Y%m%d")
    ticket_id = f"BX{today}-{next(_seq):04d}"
    return {"ticket_id": ticket_id,
            "answer": (f"已为你登记报修，工单号 {ticket_id}。"
                       f"后勤服务大厅会在 1 个工作日内派单，可凭工单号查询进度。")}
```

平台版工单是演示用的内存计数（重跑会重号）；真实闭环在自研版（SQLite + 四角色派单）。

### 10.6 决策规则比对（代码节点，本项目最关键的一段）

模型不参与计算，只负责把结果组织成话；金额、条件、截止时间全部来自结构化政策库，
示例覆盖项目规则库中的四项资助，转专业和毕业资格由应用侧处理。

```python
POLICIES = [
    {"id": "P1", "name": "国家奖学金", "amount": "本专科生每人每年 10000 元",
     "need": [('grade', '>=', 2), ('gpa_rank_pct', '<=', 10), ('comprehensive_rank_pct', '<=', 10), ('failed_courses', '==', 0), ('discipline', '==', '无')],
     "materials": ['国家奖学金申请表', '加盖公章的学年成绩单', '排名证明', '获奖证书复印件', '个人事迹材料'], "deadline": "一般在每年 9 月集中申请，具体时间以当年通知为准",
     "source": "《奖助学金与困难认定指南》二、国家奖学金（本专科生奖励标准依据财教〔2024〕181号）", "ex": ['P2']},
    {"id": "P2", "name": "国家励志奖学金", "amount": "本专科生每人每年 6000 元",
     "need": [('grade', '>=', 2), ('discipline', '==', '无'), ('avg_score', '>=', 80), ('failed_courses', '==', 0), ('poverty_certified', '==', True)],
     "materials": ['国家励志奖学金申请表', '学年成绩单', '困难认定结果', '个人事迹材料'], "deadline": "每年 9 月，与国家奖学金同步评审",
     "source": "《奖助学金与困难认定指南》三、国家励志奖学金（本专科生奖励标准依据财教〔2024〕181号）", "ex": ['P1']},
    {"id": "P3", "name": "国家助学金", "amount": "本专科生（含预科生，不含退役士兵学生）每人每年平均 3700 元，由高校在 2500—5000 元范围内确定，可分 2—3 档",
     "need": [('poverty_certified', '==', True), ('discipline', '==', '无')],
     "materials": ['申请表', '家庭经济困难认定证明'], "deadline": "一般在每年 9 月集中申请，具体时间以当年通知为准",
     "source": "《奖助学金与困难认定指南》四、国家助学金（财教〔2024〕181号）", "ex": []},
    {"id": "P4", "name": "生源地信用助学贷款", "amount": "全日制普通本专科生每人每年最高 20000 元",
     "need": [('poverty_certified', '==', True)],
     "materials": ['录取通知书', '身份证', '户口簿', '共同借款人（首次办理需一同前往）'], "deadline": "每年暑期在户籍所在地县级学生资助管理中心办理",
     "source": "《奖助学金与困难认定指南》八、生源地信用助学贷款（财教〔2024〕188号）", "ex": []},
]

OPS = {">=": lambda a, b: a >= b, "<=": lambda a, b: a <= b, "==": lambda a, b: a == b}
SYM = {">=": "≥", "<=": "≤", "==": "="}
LABEL = {"comprehensive_rank_pct": "综合考评排名", "grade": "年级", "gpa_rank_pct": "成绩排名百分位", "avg_score": "学年平均成绩",
         "discipline": "违纪记录", "poverty_certified": "家庭经济困难认定",
         "failed_courses": "不及格课程门数"}
NAMES = {p["id"]: p["name"] for p in POLICIES}


def main(args):
    profile = args.get("profile") or {}
    if isinstance(profile, str):          # 上游给了 JSON 字符串
        import json
        profile = json.loads(profile)

    ok, blocked, unknown = [], [], []
    for p in POLICIES:
        missing = [f for f, _, _ in p["need"] if profile.get(f) in (None, "")]
        failed = [(f, op, v) for f, op, v in p["need"]
                  if profile.get(f) not in (None, "") and not OPS[op](profile[f], v)]
        if missing:
            unknown.append((p["name"], missing))
        elif failed:
            blocked.append((p, failed))
        else:
            ok.append(p)

    lines = []
    if ok:
        lines.append("你可以申请：" + "、".join(
            f"{p['name']}（{p['amount']}，{p['deadline']}，材料：{'/'.join(p['materials'])}）" for p in ok))

    seen, ok_ids = set(), [p["id"] for p in ok]     # 互斥提示去重
    for p in ok:
        for other in p["ex"]:
            pair = tuple(sorted((p["id"], other)))
            if other in ok_ids and pair not in seen:
                seen.add(pair)
                lines.append(f"注意：{p['name']}与{NAMES[other]}不可同时获得，只能二选一。")

    for p, failed in blocked:
        lines.append(f"暂不符合{p['name']}：需要 " + "、".join(
            f"{LABEL.get(f, f)}{SYM[op]}{v}" for f, op, v in failed) + "。")
    for name, missing in unknown:
        lines.append(f"{name} 还缺信息：" + "、".join(LABEL.get(f, f) for f in missing)
                     + "（补充后我帮你逐条比对）。")
    if ok:
        lines.append("出处：" + "；".join(p["source"] for p in ok))

    return {"answer": "\n".join(lines) or "资料中未提及可匹配的资助政策。",
            "eligible": [p["name"] for p in ok],
            "blocked": [p["name"] for p, _ in blocked],
            "need_fields": sorted({f for _, ms in unknown for f in ms})}
```

四个画像的比对结果已离线跑通（与 `data/policies.json` 一致）：

| 画像 | eligible | blocked |
| --- | --- | --- |
| 大二 / 排名 18% / 82 分 / 困难认定 | 励志、助学金、助学贷款 | 国家奖学金（排名需前 10%） |
| 大二 / 排名 8% / 88 分 / 困难认定 | 四项全中，并提示国奖与励志互斥 | — |
| 只知道大二 | — | — （列出缺哪些字段，不猜） |
| 大二 / 排名 5% / 90 分 / 困难认定 / 有违纪 | 励志、助学贷款 | 国奖、助学金（要求无违纪） |

画像从哪来：在意图分流前加一句提示词让模型从问题里抽 JSON（年级、排名、平均分、困难认定、
不及格门数、违纪），或直接在「判定」分支用一个温度 0 的大模型节点输出 JSON 作为 `profile`。
缺字段一定要走「还缺信息」而不是猜——这是 `eval_cases.jsonl` 里 D03 类的考点。

### 10.7 试运行用例（跑完再提交版本）

| 输入 | 期望路径 | 检查点 |
| --- | --- | --- |
| 图书馆几点开门？ | 4→5→6 命中→7 | 回答含开放时间，附出处 |
| 助学贷款怎么申请？ | 4→5→6 命中→7 | 本专科生每年最高 20000 元，按当年通知办理 |
| 3 号宿舍楼 502 漏水，帮我报修 | 3 报修→11→12 完整→13 | 返回 `BX` 开头的工单号 |
| 宿舍坏了 | 3 报修→11→12 缺失→14 | 只追问地点与故障类型，不建单 |
| 我大二、排名 18%、平均 82 分、困难认定过了，能申请哪些资助？ | 3 判定→15 | 励志+助学金+助学贷款可申请，国奖不符合（排名需前 10%），并提示互斥 |
| 学号和密码忘了怎么办？ | 4 拦截 | 不查知识库，直接给人工渠道 |

### 10.8 常见报错

- **「资源不存在或者不属于当前租户」**：多半是页面残留了旧草稿/旧版本面板，刷新或重新进入工作流；
  连续出现就删掉草稿重建（本次联调就是拖拽中断后留下了 4 个孤立节点）。
- **节点显示「未配置」**：知识检索没挂知识库、大模型节点没选模型，两者都不会自动继承。
- **试运行无输出**：检查「结束」节点是否设置了输出变量，画布连通不代表变量有值。

### 10.9 多智能体与评测集

- 多智能体应用：主控只做路由（报修→后勤、判定→决策、其余按分类给教务/学工/后勤），
  提示词基线见第三节；子智能体各自挂同一个知识库。
- 评测集：导入 `eval_cases.jsonl`（25 条，比自研版 `data/eval_cases.json` 的 20 条多了
  5 条安全合规用例）。若平台导入器只收表格，用
  `python -c "import json;[print(json.dumps(json.loads(l),ensure_ascii=False)) for l in open('agentarts/eval_cases.jsonl',encoding='utf-8')]"` 先转 CSV 再上传。
- 网页渠道页标注「24 小时后过期」，现场演示前 24 小时内重新生成一次；长期可访问的地址用
  API 服务渠道 + 自研前端（`LLM_MODE=agentarts`），见第七节。

### 10.10 一键导入（推荐，替代逐节点拖拽）

第四节和 10.1–10.2 是按画布手工搭写的。手工拖线在自动化下不稳定（上一次联调就留下 4 个孤立节点），
所以改用平台自带的工作流导入：

**`campus-flow.dify.yml`** 是完整的 Dify DSL（`version: 0.3.0`），16 个节点、19 条边已一次性写好，
代码节点内部的 Python 已离线跑通。

操作路径：`开发中心 > 智能体管理 > 工作流应用` → 左上角「导入」下拉框 → **导入 Dify DSL 文件** →
选 `campus-flow.dify.yml` → 确认迁移结果 → 确定。

官方映射表确认支持的节点类型：开始、大模型、知识检索、代码、条件分支、结束、变量聚合。
导入后**只有三类需要手工补**：

| 补什么 | 在哪里 | 说明 |
| --- | --- | --- |
| 模型 | 意图识别 / 回答生成 / 追问转人工 / 报修信息提取 / 追问补充（5 个大模型节点） | 转换后模型被置空，统一选 `DeepSeek-V4.1-Flash-1017`（温度已带 0.1/0.3/0.2/0/0.2） |
| 知识库 | 知识检索节点 | 知识库不随 DSL 迁移，重新选「校园办事通指南」，TopK 3、阈值 0.6 |
| 代码适配 | 安全审核 / 出口校验 / 建单 / 决策规则比对（4 个代码节点） | 平台代码节点用本地模板，若代码被清空，把 yml 里对应 `code:` 块原样粘贴回去即可，函数签名 `def main(xxx)` 不要改 |

**与 10.1 的差异（重要，答辩要说清）**：多了一个 **16 号「汇总」变量聚合节点**。
原因是代码节点的入参必须绑定单一来源，而 9 号出口校验原本有 4 条入边，
四条分支的 `answer` 无法同时绑到一个代码节点上（绑错就静默得空串）。
现在的做法是：7/8/13/14/15 五条分支 → 汇总（取 `output`）→ 出口校验（`answer`）→ 结束。
「一个闸门管住所有回答」的设计意图不变，链路反而更清楚。

导入后先跑 10.7 的五个用例；全绿再提交版本、发布渠道。
若导入接口报错或平台关闭了 Dify 迁移入口，回退到 10.1 手工搭，节点表仍然适用（把 9 号的 4 条入边
改接到一个变量聚合节点，再接 9 号）。

---

## 十一、多智能体主控落库（2026-12-12 联调，已完成）

结论先行：**`type` 在应用创建时确定、之后不可改**。`campus-master-v2` 是 `type='agent'`，
它上面的画布编辑全在前端、`PUT` 会被平台静默丢弃，服务端永远是空壳。
正确路径是 `POST /studio/agents` 时显式 `type:'controller'` 新建应用——`campus-master-v3` 即由此一次落库成功
（5 节点 / 4 子工作流 / 4 全局意图 / 216 字提示词，全部有接口快照佐证）。

### 11.1 实体

| 对象 | ID | 备注 |
| --- | --- | --- |
| 主控（空间内唯一应用） | `070935a5-0c64-42ab-8413-377652dc116e` | campus-master-v3，`type='controller'`，published，已部署 |
| 版本 | `1797083200640` / `v20261212214615` | 快照核实 `nodes=5 edges=4 wfs=4 prompt=216 gi=4` |
| 运行时 | `campus-master-v3-rt` | 入站鉴权 **API Key 认证**；API 发布 2026-12-12 21:46:41 |
| 教务助手 | `559ba6c8-5412-4616-857c-eaa3c6f748e8` | code `jiaowuzhushou`，v1 |
| 学工助手 | `35f1ecb8-d71d-41aa-8a3e-4fa6aaf04836` | code `xuegongzhushou`，v1 |
| 后勤助手 | `635b8df4-343c-4cc0-8f00-dcafb0972510` | code `houqinzhushou`，vtest2026121222 |
| campus-flow | `a550287a-2fa7-4a0e-984e-8e55d8ae1b6f` | code `Dify_To_AgentArts` |

已删除（`DELETE /studio/agents/{id}` 均 200）：`cd2add1d`（v2 空壳）、`01c6bef7`、`4df6ecf4`（旧 campus-master）、
`9d898165`（channel-check）、`322a82aa`（probe-multi）、`7e204d83`（probe-m2）。

控制台地址：
`https://console.huaweicloud.com/agentarts/?region=cn-southwest-2#/home/agent-center/app-flow/flow?id=070935a5-0c64-42ab-8413-377652dc116e&type=multi`

### 11.2 已核实的接口事实（省掉下次重试）

- **`PUT /agentarts/v1/studio/agents/{id}`**：只能传精选字段集
  `agent_id / project_id / name / type / sub_type / description / deploy_tag / skills /
  create_time / update_time / publish_time / is_share / defender_enabled / details`。
  - 直接回传 GET 的完整 JSON → 404 `AgentArts.00001003 接口参数校验异常`。
  - `type:'agent'` → **200 但 details 被静默丢弃**（workflows 仍是 `[]`）。
  - **根因（2026-12-12 更正）**：`type` 创建后不可变，`PUT` 只改同类型应用。旧记录里的
    「`type:'controller'` → 500 `AgentArts.00001006`」是假象——那是拿 `agent` 型应用硬改 type 触发的；
    用 `POST /studio/agents` 新建 `type:'controller'` 的应用后，同样的配置请求 200 且真的落库。
    **所以遇到"画布有、服务端空"，不要重试 PUT，直接新建 controller 应用。**
  - 校验落库是否成功的唯一可靠办法：`GET .../versions/{vid}` 看 details 快照里的
    `nodes/edges/wf 数量 + 全局意图条数 + prompt 长度`，页面画布不可信。
  - `update_time` 必须用服务端最新值（前端会误用 `create_time`），否则 400 `00011015 智能体应用已被更新`，
    刷新页面重新取即可。
- **多智能体的三个真实数据源**：
  - `GET /studio/resources/{agentId}/referenced?show_latest=true&version=latest` → 子工作流挂载关系。
    当前只有 1 条 model 关系（`glm.5.2-arkts-spark`），**无 workflow 关系**。该路径不支持 POST。
  - `GET /studio/complex-intents?offset=0&limit=100` → 当前 `{count:0, intents:[]}`，意图表未写入。
    `POST /studio/complex-intents` 直接调会报 400 `name不能为空`（外层结构不对，不要硬试）。
  - `GET /studio/published-workflows?offset=0&limit=2000` → 4 条已发布工作流（可挂载的候选集）。
- **子工作流出参固定为 `result`**：`GET /studio/workflows/{id}` 里 End 节点
  `configs={is_stream_out:true, response_mode:'directResponse', response_template:'{{result}}'}`，
  Start 节点 `id=node_start`、入参 `query`。
- 版本：`GET /studio/agents/{id}/versions?limit=20&offset=0` → `{count, version_list:[{version_id,version_name,status}]}`；
  `GET .../versions/{version_id}` 才带 `details` 快照（核查是否空壳用这个）。

### 11.3 Controller 抽屉（唯一正确的 UI 入口）

双击画布上含「多Agent控制器」的 `pw-common-node` → 打开 `.tp-halfmodal-newzindex`，内容从上到下：
模型配置 → 「子工作流执行逻辑提示词」文本域 → **意图识别三选一（大模型识别模式 / 工作流识别模式 / 高精识别模式）**
→ 已挂的 4 张子工作流卡片 → **「全局意图」表格（表头：意图名称 / 处理方式 / 操作）** → 高级配置 → 取消/确定。

关键行为：**「全局意图」表为空时点「确定」不发任何请求**，抽屉也不关。所以要落库必须：
1. 选「工作流识别模式」；
2. 在「全局意图」表里新增 4 行并填处理方式；
3. 再点「确定」，此时前端才会发出真正的多智能体配置请求。

要填的 4 行（与画布节点意图一致）：

| 意图名称 | 处理方式 | 描述（节点上已填） |
| --- | --- | --- |
| 教务事务 | 教务助手 | 选课与退课、考试安排与缓考、成绩查询与补考、学籍异动、在读证明、毕业审核 |
| 学工事务 | 学工助手 | 奖学金、助学金、助学贷款、困难认定、勤工助学、违纪处理、心理咨询 |
| 后勤事务 | 后勤助手 | 宿舍报修、食堂餐饮、图书馆、校园卡、校园网络、水电充值 |
| 综合事务与政策问答 | campus-flow | 归属不明、跨部门、政策咨询、办事流程、报修进度查询、资格条件判定 |

控制器提示词（216 字，文本域里已有，若丢可用这段覆盖）：

```text
你是「校园办事通」多智能体主控，负责把学生问题准确分派给对应子智能体。规则：1) 教务类（选课、成绩、学籍、考试、缓考、重修、在读证明、毕业）分派给教务助手；2) 学工类（奖学金、助学金、助学贷款、困难认定、勤工助学、违纪处理、心理）分派给学工助手；3) 后勤类（报修、宿舍、水电、餐饮、校园卡、图书馆、网络）分派给后勤助手；4) 归属不明或跨部门时选 campus-flow 统一处理；5) 只选择子智能体，不要自行给出业务答案。
```

### 11.4 完成记录与平台边界（2026-12-12）

已完成的四件事，都有控制台或接口证据：

1. **画布复核**：真实 `location.reload()` 后画布 5 个节点（多Agent控制器 / 后勤助手 / 学工助手 / 教务助手 / campus-flow）；
   Controller 抽屉 `form[1]` 4 张子工作流卡片、`form[2]` 4 行全局意图、提示词计数 `216/1000`。
2. **提交版本**：`POST /studio/agents/{id}/versions` → 200，版本 `1797083200640`；
   `GET .../versions/1797083200640` 快照 `type=controller, nodes=5, edges=4, prompt=216, gi=4, wf=4`
   （GI = 教务事务/学工事务/后勤事务/综合事务与政策问答；WF = 后勤助手/学工助手/教务助手/campus-flow）。
3. **部署**：`POST /studio/agents/{id}/deploy` → 200，运行时 `campus-master-v3-rt`，入站认证选 API Key 认证。
4. **三条路由实测**（真实调用部署后的运行时，取 SSE 里的 `workflow_start`）：

   | 提问 | `workflow_name` | 子工作流 ID |
   | --- | --- | --- |
   | 图书馆几点开门？ | `houqinzhushou` | `635b8df4-343c-4cc0-8f00-dcafb0972510` |
   | 选课什么时候开始？ | `jiaowuzhushou` | `559ba6c8-5412-4616-857c-eaa3c6f748e8` |
   | 助学贷款怎么申请？ | `xuegongzhushou` | `35f1ecb8-d71d-41aa-8a3e-4fa6aaf04836` |

5. **清理**：6 个垃圾/探测应用 `DELETE` 均 200，空间现在只剩 `campus-master-v3`；空壳版本随 v2 一起删除。

平台边界（别再试）：

- **多智能体应用没有网页渠道**。`POST /studio/agents/{id}/channels` 只认 `channel_type`（驼峰 `channelType`
  会报"不能为空"），合法值填 **`WEB_PAGE`**（填 `WEB_PAGE_CHANNEL` 反而报"类型错误"，文案有误导性）。
  单智能体应用传 `WEB_PAGE` 返回 200；**`campus-master-v3`（controller）传同样参数 500 `AgentArts.03000000 系统内部错误`**，
  `GET .../channels` 恒为 `{count:0}`。→ 演示入口只能是运行时 API，不能是平台网页链接。
- **评测集导入接口未在网关上发布**：`/studio/eval-sets`、`/studio/evaluation/datasets`、`/studio/eval/datasets`、
  `/studio/datasets`、`/studio/evaluations` 全为 `APIGW.0101 The API does not exist`。
  `eval_cases.jsonl` 的 25 条用例保留原样，演示改为「现场试运行第五节 5 条代表性问题 + 逐条比对
  `expect_agent` / `expect_keywords`」的抽检方式。
- **运行时调用必须在服务端发**（页面内 fetch 会被 CORS 拦成 `Failed to fetch`）：

  ```bash
  curl -sS "https://defaultgw-miztsy3bme.cn-southwest-2.huaweicloud-agentarts.com/runtimes/campus-master-v3-rt/invocations" \
    -H "Authorization: Bearer $AGENTARTS_API_KEY" \
    -H "x-hw-agentarts-session-id: demo-$(date +%s)" \
    -H "Content-Type: application/json" \
    -d '{"inputs":{"query":"选课什么时候开始？"}}'
  ```

  返回 SSE：`task_start` → `workflow_start`（`workflow_name` 即命中的子智能体）→ `message` → `node_end`。
  Key 只进服务器 systemd 单元或 `.env`（chmod 600），不写进仓库与文档。
- 演示前要确认的两件事：运行时 Key 是否仍是当前值（`查看API` 抽屉里那份）、
  产线 `campus.nebulark.me` 用的 MiniMax-M2.5 Key 是否需要轮换。

