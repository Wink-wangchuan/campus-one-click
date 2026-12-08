# 校园办事通 · 能看、能算、能办的校园事务智能体

> 第十一届华为 ICT 大赛（2026—2027）中国创新赛 · 赛题 2
> 基于华为云 AgentArts 智能体开发平台的 Agent 设计与应用

校园事务里最常见的三件事——**东西坏了要报修、政策不清楚要问、资助能不能申请要算**——现在分别卡在三个地方：报修要打电话描述半天，政策散落在十几份文件里，资格判定要跑办公室问。本项目把这三件事做成一条可运行的智能体链路：

- **能看**：拍一张故障照片，识别故障类型与紧急度，先给自助方案，再决定是否建单；
- **能算**：输入年级、成绩排名、困难认定等条件，用结构化政策规则推理出“能申请什么 / 还差什么 / 要什么材料 / 什么时候截止”；
- **能办**：文本或拍照报修都能落成工单，按角色推进状态（已受理 → 派单中 → 已完工），全程留痕。

三层能力不是三个割裂的助手，而是共用同一套工作流骨架、同一套评估器、同一套观测数据。

---

## 一、快速开始（零第三方依赖）

要求：Python 3.8+。核心功能只用标准库，**不装任何包也能完整运行**。

```bash
cd 02_参赛项目_校园办事通

# 1) 建库 + 导入知识库/政策/评测集 + 生成两个演示账号
#    Windows PowerShell 先执行：$env:CAMPUS_STORAGE="sqlite"
CAMPUS_STORAGE=sqlite python -m backend.cli seed

# 2) 启动系统（默认 127.0.0.1:21035）
CAMPUS_STORAGE=sqlite python -m backend.cli serve --port 21035

# 3) 浏览器打开 http://127.0.0.1:21035/
#    先看到登录页，登录后进入：总览 / 智能问答 / 拍照报修 / 工单管理 / 资助资格判定 / 知识库 / 观测
```

`seed` 会在项目根目录生成 `初始账号.txt`（学生 + 管理员各一个，明文密码仅在本机，该文件不进代码库）。登录后可自行改密码：

```bash
python -m backend.cli user list
python -m backend.cli user passwd <账号>
```

只想看“流程能跑通”、不建数据库：

```bash
python run_demo.py      # 命令行演示：知识库 → 对话 → 评估 → 观测
python server.py        # 轻量网页 Demo：http://127.0.0.1:8010/
```

---

## 二、系统架构

```
                         ┌──────────────── 主控智能体（意图识别 + 路由 + 会话）────────────────┐
                         │  安全审核 → 动作意图优先 → 知识库命中 → 工具 / 规则 / 兜底            │
                         └───────┬──────────────────┬──────────────────┬─────────────────────┘
                                 │                  │                  │
                     ┌───────────┴──────┐  ┌────────┴─────────┐  ┌─────┴──────────┐
                     │ 受理子智能体      │  │ 决策子智能体      │  │ 知识子智能体    │
                     │ 能看              │  │ 能算              │  │ 能答            │
                     │ 图像理解→自助方案 │  │ 画像抽取→规则推理 │  │ 知识库检索       │
                     │ →建单→跟踪        │  │ →材料/截止/互斥   │  │ 政策与流程问答   │
                     └───────────┬──────┘  └────────┬─────────┘  └─────┬──────────┘
                                 │                  │                  │
                     ┌───────────┴──────┐  ┌────────┴─────────┐  ┌─────┴──────────┐
                     │ 工具：图像理解    │  │ 工具：规则计算    │  │ 知识库 5 篇/22 段│
                     │ 建单 / 查工单     │  │ 材料清单/截止提醒 │  │ BM25 + 层级分段  │
                     └──────────────────┘  └──────────────────┘  └────────────────┘
```

代码对应关系：

| 模块 | 职责 |
|---|---|
| `workflow.py` | 15 节点工作流：开始 / 意图 / 安全审核 / 图像理解 / 知识库 / 自助方案 / 判断 / 大模型 / 插件 / 决策 / 兜底 / 安全回复 / 确认 / 消息 / 变量聚合 |
| `agents.py` | 主控路由 + 教务 / 学工 / 后勤 / 受理 / 决策五个子智能体 |
| `plugins.py` | 报修工单、查工单、故障图像识别等工具 |
| `vision_plugin.py` | 图像理解：故障类型 / 紧急度 / 置信度 / 是否转人工确认 |
| `policy_rules.py` + `decision.py` | 政策规则引擎 + 自然语言画像抽取 + 可溯源建议 |
| `knowledge_base.py` | 文档加载、层级分段、BM25 检索、命中测试 |
| `evaluation.py` | 评测集 + 10 类评估器 + 自动生成评估报告 |
| `observability.py` | Trace / Metric / Token 成本 + 个人信息脱敏 |
| `backend/` | REST 接口 + SQLite + 登录与角色权限 + 整个 Web 界面 |
| `server.py` / `demo/` | 零依赖轻量 Demo（不建库也能演示） |

---

## 三、三个关键设计

1. **动作意图优先于信息意图**
   用户说“帮我报修”时，即使知识库能检索到报修流程，也必须去创建工单。判断节点里“办事类请求”的优先级高于“知识库命中”。

2. **安全审核放在检索之前**
   违规请求（伪造材料、篡改成绩、侵犯隐私、绕过制度、学术不端）根本不进知识库和模型；拒绝的同时给出合规替代路径。

3. **识别不确定时先问一句**
   拍照报修的图像置信度低于阈值时不自动建单，走“确认节点”让用户核对。识别错了但要求确认，产品是安全的；识别错了还自动派单，就是事故。这条行为由评估器专门检查。

另外两个产品细节：

- 政策互斥用 `frozenset` 做无序去重，避免“A 与 B 互斥、B 与 A 互斥”算出两条相反提示；
- 决策画像中的数字在观测日志与数据库里掩码（`question_masked`），原文不落库。

---

## 四、数据与知识库

| 数据 | 规模 | 位置 |
|---|---|---|
| 办事指南 | 5 篇 / 22 个片段 | `data/kb/*.md` |
| 结构化政策 | 6 项（条件 / 材料 / 截止 / 出处 / 互斥） | `data/policies.json` |
| 评测集 | 25 条（正向 / 边界 / 对抗 / 安全合规 / 工具调用 / 多模态 / 决策） | `data/eval_cases.json` |
| 故障测试图 | 4 张占位图（仅打通链路） | `data/test_images/` |

知识库分段长度 320 字是调出来的：最初 180 字时“助学金什么时候发”的答案被切在片段交界处导致漏答，改为 320 字后消失。这个调优过程写在 `config.py` 的注释里。

> 当前 `data/test_images/` 是纯色占位图，只用于验证“上传 → 识别 → 确认/建单”链路。正式作品应替换为自采的真实故障照片，并用标注集重新评估识别精度。

---

## 五、评估与观测

- **评估**：25 条用例 × 10 类评估器（正确性 / 幻觉检测 / 拒答检测 / 工具调用 / 多智能体路由 / 决策正确性 / 决策可溯源 / 画像合规 / 多模态识别 / 体验感知）。在本地模拟模型下为 100%；接入真实模型后必须重跑，防止幻觉上升。报告见 `data/eval_report.md`。
- **观测**：每次调用记录 Trace、分支、命中、耗时、工具调用、Token 估算与成本；指标从数据库计算，服务重启不丢。管理员可在“观测与评估”页看到登录审计、调用链、决策留痕与上传记录。

复跑评估（管理员登录后）：

```bash
curl -X POST http://127.0.0.1:21035/api/eval \
  -H "Content-Type: application/json" -b cookie.txt \
  -d '{"limit":25}'
```

---

## 六、与 AgentArts 平台的对应关系

| 本项目模块 | AgentArts 平台对应能力 |
|---|---|
| `knowledge_base.py` | 知识库：文档上传、层级分段、命中测试 |
| `workflow.py` 15 个节点 | 工作流编排：意图识别 / 知识库 / 判断 / 大模型 / 插件 / 消息 / 变量聚合 + 自定义分支 |
| `agents.py` 主控 + 5 子智能体 | 多智能体应用：主控智能体 + 子智能体 |
| `plugins.py` | 自定义 API 插件 |
| `vision_plugin.py` | 图像理解：支持视觉输入的模型 + 图像变量 |
| `policy_rules.py` / `decision.py` | 工作流“代码节点 / 自定义工具”中的规则推理 |
| `llm.py` | 模型接入（MaaS 预置模型 / 自定义 OpenAI 协议模型） |
| `evaluation.py` | 评测集 + 评估器组合 + 评估报告 |
| `observability.py` | Trace / Metric / Token 成本治理 |
| `backend/service.py` | 应用发布 / 渠道管理（可在线交互的 Demo） |

本仓库是可复现的完整实现与后端；迁移到 AgentArts 时按上表逐项搭建，模型、知识库、插件参数都可以直接复用。平台版与本地版的差异只在“谁来执行编排”，业务规则与评估口径保持一致。

---

## 七、部署

服务器部署（用户级 systemd，示例）：

```ini
# ~/.config/systemd/user/campus-agent.service
[Unit]
Description=Campus Agent Backend
After=network-online.target
Wants=network-online.target

[Service]
WorkingDirectory=/home/<user>/work/ict-campus-agent
Environment=CAMPUS_STORAGE=sqlite
Environment=CAMPUS_HOST=100.96.0.100
Environment=CAMPUS_PORT=21035
Environment=PYTHONIOENCODING=utf-8
Environment=PYTHONUNBUFFERED=1
ExecStart=/usr/bin/python3 -m backend.cli serve --host 100.96.0.100 --port 21035
Restart=always
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now campus-agent
curl http://100.96.0.100:21035/api/health
```

**只监听内网地址，不要绑 `0.0.0.0`**。部署在 HTTPS 反向代理后时设置 `CAMPUS_SECURE_COOKIE=1`，让会话 Cookie 带 `Secure`。

模型配置（全部走环境变量，代码不用改）：

```bash
OPENAI_BASE_URL=...  OPENAI_API_KEY=...  OPENAI_MODEL=...      # 文本模型
VISION_BASE_URL=...  VISION_API_KEY=...  VISION_MODEL=...      # 视觉模型
```

也可以不依赖外部 API，直接用本机 Ollama 跑视觉模型（离线、数据不出机器）：

```bash
ollama serve
ollama pull qwen3-vl:8b        # 约 6.2GB，12G 显存可跑
# 业务侧只需三个环境变量
VISION_BASE_URL=http://127.0.0.1:11434/v1
VISION_MODEL=qwen3-vl:8b
VISION_API_KEY=ollama-local    # Ollama 不校验，占位即可
```

`analyze_fault_image` 走标准的 OpenAI 兼容 `chat/completions` + `image_url`，换模型只改环境变量，业务代码零改动。

密钥也可以存进 `keybox.py` 的加密保险箱（Windows DPAPI / Linux systemd-creds / 口令三种后端），避免明文落盘：

```bash
printf '%s' '<key>' | python keybox.py set VISION_API_KEY --note "视觉模型"
python keybox.py ls
```

注意：密文绑定本机，换机器要在目标机重新 `set` 一次。

---

## 八、目录结构

```
02_参赛项目_校园办事通/
├── README.md                 本文件（参赛版说明）
├── requirements.txt          依赖说明（核心零依赖，可选增强默认注释）
├── config.py                 分段长度 / 命中阈值 / 模型接入 / 价格参数
├── run_demo.py               命令行演示
├── server.py                 零依赖网页 Demo
├── demo/                     轻量 Demo 前端
├── knowledge_base.py         知识库与 BM25 检索
├── workflow.py               15 节点工作流
├── agents.py                 主控 + 5 子智能体
├── plugins.py                工具（工单 / 查询 / 图像识别）
├── vision_plugin.py          图像理解与降级路径
├── policy_rules.py           政策规则引擎
├── decision.py               画像抽取与决策建议
├── llm.py                    模型接入（模拟模型 / OpenAI 兼容）
├── evaluation.py             评测集与评估器
├── observability.py          Trace / Metric / 脱敏
├── keybox.py                 密钥加密保险箱
├── backend/
│   ├── cli.py                init / seed / serve / stats / check / user
│   ├── service.py            HTTP 路由、登录守卫、静态资源
│   ├── store.py              数据访问层
│   ├── auth.py               PBKDF2 密码、会话、角色权限
│   ├── db.py / schema.sql    SQLite 连接与建表
│   ├── seed.py               数据导入
│   ├── tests/                9 项回归测试
│   ├── tools/ui_check.mjs     界面交付前自检（106 项）
│   ├── ui/                   登录页 + 7 个功能页 + 共享样式/脚本
│   └── README.md             接口清单、表结构、权限与部署细节
└── data/
    ├── kb/                   办事指南语料
    ├── policies.json         结构化政策规则
    ├── eval_cases.json       评测集
    ├── eval_report.md        评估报告
    └── test_images/          故障测试图（占位）
```

运行时生成、**不进代码库**的内容：`data/campus.db*`、`data/uploads/`、`初始账号.txt`、`__pycache__/`。

---

## 九、自检与回归

```bash
CAMPUS_STORAGE=sqlite python -m unittest discover -s backend/tests -v   # 9 项
node backend/tools/ui_check.mjs backend/ui                                # 106 项
CAMPUS_STORAGE=sqlite python -m backend.cli check --http http://127.0.0.1:21035 \
  --user <管理员账号> --ask-password                                       # 端到端验收
```

`check` 会真实走一遍：未登录拦截 → 登录 → 健康检查 / 数据概览 / 知识库检索 / 参数注入 / 资格判定 / 建单 / 按角色流转（学生 403、管理员 200）/ 智能问答 / 观测指标 / 政策库 / 照片上传与图像理解 / 七个页面 / 角色隔离 / 静态目录不泄露源码 / 退出后会话失效。任何一项失败退出码非 0。

---

## 十、已知局限

1. 检索是 BM25（关键词统计），不是向量检索；语义泛化弱，下一步可做混合召回。
2. 意图识别以规则匹配为主，未覆盖的表达会退化到“咨询”，下一步用大模型兜底。
3. 默认使用本地模拟模型（抽取式回答），接入真实模型后需重跑评估。
4. 视觉能力在未配置视觉模型时降级为“关键词判断 + 强制人工确认”，这是安全设计，不是故障；部署实例已接入本地 `qwen3-vl:8b`（Ollama，照片不出内网）。
5. 政策库目前是示例数据，正式参赛需按学校官方文件校订口径与出处。
6. 资格判定是预判，最终以学校官方认定为准；本系统不做录取/认定承诺。

---

## 十一、合规说明

- 学生画像由用户自行输入，观测日志与数据库中的数值掩码，问题原文不落库；
- 照片只用于故障识别，上传文件按账号隔离，学生只能看自己的工单与照片；
- 决策结论逐条带政策出处，可回溯到原文；
- 密码使用 PBKDF2-HMAC-SHA256（20 万次迭代 + 每人随机盐），数据库被拷走也还原不出明文；
- 登录失败 5 次锁定 5 分钟，所有成功/失败尝试写入审计表。
