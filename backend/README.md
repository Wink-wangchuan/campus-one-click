# 真实数据后端（backend/）

> 这个目录是本项目的“服务端”：一套 REST 接口 + 一个真数据库。
> 演示版（`server.py`）解决"把流程跑出来"，这里解决"数据存得住、别人也调得到"。

---

## 一、它到底"真实"在哪

| 维度 | 演示版 `server.py` | 真实后端 `backend/` |
|---|---|---|
| 工单存储 | `data/tickets.jsonl`（追加写文件） | `tickets` 表（可查、可筛、可改状态） |
| 观测数据 | `data/traces.jsonl` | `traces` 表（服务重启后指标不丢） |
| 知识库 | 每次启动从 md 文件现切 | 切好存库（`kb_docs` / `kb_chunks`），带文件指纹 |
| 政策规则 | `data/policies.json` | `policies` 表（规则引擎照常读，存储换了） |
| 工单生命周期 | 只有"已受理" | 已受理 → 派单中 → 已完工，每次流转留痕 |
| 评估结果 | 一份 md 报告 | `eval_runs` 表（可对比历史） |
| 照片上传 | 存本地目录 | 存本地 + 元数据入库（对应 OBS 对象 + 元数据） |
| 个人数据 | 原样进日志 | 决策画像**掩码后**入库，问题原文不落库 |
| 谁能用 | 本机网页 | 任何能连到它的程序（网页/队友/AgentArts 插件） |

---

## 二、本机跑一遍（30 秒）

```bash
cd 02_参赛项目_校园办事通

# 1) 导入真实数据（知识库 5 篇/22 段、政策 6 项、评测集 25 条 + 迁移历史 jsonl + 初始账号 2 个）
CAMPUS_STORAGE=sqlite python -m backend.cli seed
#    ↑ 会顺便建两个演示账号（学生 / 管理员），初始密码写在项目根目录的 初始账号.txt
#      （服务器上该文件是 600 权限；不想用初始密码就自己改：见下面「user passwd」）

# 2) 看看有哪些账号
CAMPUS_STORAGE=sqlite python -m backend.cli user list

# 3) 端到端自测（未登录是否被拦 → 登录 → 检索/判定/建单/改状态/问答/指标/上传 → 界面）
CAMPUS_STORAGE=sqlite python -m backend.cli check
CAMPUS_STORAGE=sqlite python -m backend.cli check --http http://127.0.0.1:21035 \
    --user 2535102030243 --ask-password        # 对着已起的服务测（推荐）

# 4) 起服务
CAMPUS_STORAGE=sqlite python -m backend.cli serve --port 21035
#    浏览器打开 http://127.0.0.1:21035/  ← 先看到登录页，登录后进系统（总览/问答/报修/…）
#    状态页 http://127.0.0.1:21035/status （运维用，也要登录）
```

Windows PowerShell 里把 `CAMPUS_STORAGE=sqlite` 换成先执行
`$env:CAMPUS_STORAGE="sqlite"`。

### 参赛演示与升级验收

- 学生从首页进入智能问答、资助判定、设施报修或本人报修进度。首次提交照片时保存识别结论，低置信度时由提交人核对。一个照片上传只能形成一张工单。
- 管理员可以看历史工单和运维记录。学生只能查本人在新版提交的工单和照片。缺少归属字段的历史记录保存在库中，由管理员查看。
- 在隔离环境运行 `python -m unittest discover -s backend/tests -v` 和 `node backend/tools/ui_selfcheck.mjs backend/ui`。HTTP 自测会创建工单和上传记录，适用于测试地址。
- 升级已有服务时，先用 SQLite 的在线备份功能备份数据库，再更新程序文件并重启服务。启动时自动补齐字段和索引，服务器的 DB、上传目录、账号文件和模型配置沿用现有内容。部署在 HTTPS 反向代理后时，可配置 `CAMPUS_SECURE_COOKIE=1`。

---

## 三、已经部署在这台服务器上

| 项 | 值 |
|---|---|
| 服务器 | `2407-70`（tailnet `100.96.0.100`），Debian 13 / Python 3.13 |
| 工作区 | `/home/zhangjunkai/work/ict-campus-agent` |
| 访问地址 | **http://100.96.0.100:21035/** （tailnet 内可访问） |
| 服务名 | `campus-agent.service`（用户级 systemd，已 enable，开机自启） |
| 数据文件 | `data/campus.db`（SQLite，含知识库/政策/工单/观测/评估/账号） |
| 账号 | 服务器上有 2 个：学生 `2535102030243`、管理员 `houqin`；**初始密码在服务器的 `~/work/ict-campus-agent/初始账号.txt`（600 权限，不进代码库）** |
| 视觉模型 | 代码支持 OpenAI 兼容视觉接口（默认 `deepseek-v4-flash-vision-exp`）。**当前服务器上的保险箱条目是在另一台机器加密的，systemd-creds 解不开（`/api/health` 会如实显示“未接入”），实际运行在“关键词判断 + 强制人工确认”降级路径**。在目标机重新 `python3 keybox.py set VISION_API_KEY` 后即可启用真实识别。详见「六·六」 |
| 日志 | `journalctl --user -u campus-agent -f` |

看服务器上的初始密码（在服务器本机执行，密码不会经过任何聊天/日志）：

```bash
cat ~/work/ict-campus-agent/初始账号.txt      # 看完记得别外传；登录后建议改密码
python3 -m backend.cli user passwd 2535102030243   # 改成自己的密码（隐藏输入两遍）
python3 -m backend.cli user add <账号> --role 学生 --name 谁 --dept 哪个班 --gen-password
```

常用运维命令（在服务器上执行）：

```bash
systemctl --user status  campus-agent      # 看状态
systemctl --user restart campus-agent      # 改完代码重启
systemctl --user stop    campus-agent      # 停
journalctl --user -u campus-agent -n 50    # 看最近 50 行日志
```

从 Windows 这边（本机有密钥，免密）验收：

```bash
# 一次跑完全部关键链路，任何一项失败退出码非 0
python -m backend.cli check --http http://100.96.0.100:21035
```

---

## 四、接口清单

**除下面标"公开"的两个之外，所有接口都要先登录**（登录后服务端下发 HttpOnly 会话 Cookie，
浏览器自动带上；脚本/队友调用就用 `user`/`password` 先打 `/api/login`，再把 Cookie 带下去）：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 服务状态（**公开**；未登录只回"活着"，登录后才带数据库路径） |
| GET | `/api/me` | 当前登录身份（**公开**：未登录回 `{"user":null}`，界面骨架用它画顶栏） |
| POST | `/api/login` | 登录：`{"user_id","password"}` → 成功下发会话 Cookie（**公开**） |
| POST | `/api/logout` | 退出登录（删掉这条会话） |
| GET | `/api/stats` | 各表行数、知识库/工单/指标概览 |
| GET | `/api/kb/docs` | 知识库文档清单 |
| GET | `/api/kb/search?q=空调&category=后勤&k=3` | BM25 检索（与演示版同一套算法） |
| GET | `/api/policies` | 政策清单（条件/材料/截止/出处） |
| POST | `/api/decision` | 资格判定：`{"profile":{"grade":2,"avg_score":82,...}}` |
| POST | `/api/tickets` | 建单：`{"location","category","description","contact","urgency","source","image_path"}` |
| GET | `/api/tickets?status=已受理&limit=20` | 工单列表 |
| GET | `/api/tickets/<工单号>` | 工单详情（含状态流转历史） |
| POST | `/api/tickets/<工单号>/status` | 改状态：`{"status":"派单中","note":"..."}` —— **仅管理员**（学生调会得到 403） |
| POST | `/api/chat` | 走完整智能体：`{"question","image_path","profile"}` |
| GET | `/api/traces?limit=50` | 最近调用链 |
| GET | `/api/metrics` | 运行指标（从库里算，重启不丢） |
| POST | `/api/eval` | 跑评测集并入库：`{"limit":25}` —— **仅管理员** |
| GET | `/api/eval/runs` | 历史评估记录 |
| GET | `/api/users` | 账号清单（不含任何密码材料）—— **仅管理员** |
| GET | `/api/login_events?limit=30` | 登录审计（成功/失败原因 + 来源 IP）—— **仅管理员** |
| POST | `/api/upload` | 照片上传：`{"filename","data_b64","hint_text"}` |
| GET | `/` | 系统界面（未登录会 302 到 `/login.html`） |
| GET | `/status` | 朴素状态页（运维用，需登录） |

示例（在任意能连到服务器的机器上；把 `<账号>`/`<密码>` 换成自己的）：

```bash
# 登录拿会话 Cookie（-c 存起来，后面请求用 -b 带上）
curl -s -c /tmp/c.txt -X POST http://100.96.0.100:21035/api/login \
     -H "Content-Type: application/json" \
     -d '{"user_id":"<账号>","password":"<密码>"}'
curl -s -b /tmp/c.txt http://100.96.0.100:21035/api/health
curl -s -b /tmp/c.txt "http://100.96.0.100:21035/api/kb/search?q=报修"
curl -s -b /tmp/c.txt -X POST http://100.96.0.100:21035/api/decision \
     -H "Content-Type: application/json" \
     -d '{"profile":{"grade":2,"avg_score":82,"poverty_certified":true,"failed_courses":0,"discipline":"无"}}'
curl -s -X POST http://100.96.0.100:21035/api/logout -b /tmp/c.txt   # 退出
```

怎么判断"该拦的拦住了"：不带 Cookie 请求 `/api/stats` 应得 **401**；
用学生账号请求改工单状态应得 **403**；学生直接敲 `/ops.html` 会被 **302** 弹回首页。

---

## 五、数据库表（一句话一张表）

| 表 | 装什么 | 对应平台能力 |
|---|---|---|
| `kb_docs` / `kb_chunks` | 知识库文档与分段 | AgentArts 知识库 + 层级分段 |
| `policies` | 政策规则（条件/材料/出处/互斥） | 代码节点 / 自定义工具读的规则 |
| `tickets` / `ticket_events` | 工单与状态流转 | 插件写入的业务数据 |
| `traces` | 每次问答的观测数据 | 观测（Trace/Metric/成本） |
| `decisions` | 决策留痕（画像已掩码） | 合规审计 |
| `eval_cases` / `eval_runs` | 评测集与历史评估 | 评估 |
| `uploads` | 上传照片元数据 | 对象存储 OBS |
| `users` | 账号（只存 PBKDF2 派生值，不存明文密码） | 渠道/鉴权 |
| `sessions` | 登录会话（令牌 + 过期时间，可随时踢人下线） | 会话管理 |
| `login_events` | 登录审计（成功/失败原因 + 来源 IP） | 安全审计 |
| `meta` | 键值配置（如字段中文名） | — |

改表结构的入口只有一个：`backend/schema.sql`（幂等，重复执行安全）。

---

## 六、系统界面（整个系统的 UI，由本服务直接发出去）

界面不是独立的前端工程，就是这个服务的一部分：文件在 `backend/ui/`，访问根路径即可。

| 页面 | 地址 | 它解决什么 |
|---|---|---|
| 登录 | `/login.html` | **整个系统的入口**：账号 + 密码 → 身份（学生 / 管理员）；未登录访问任何功能页都会被弹到这里 |
| 系统总览 | `/` | 服务与数据是否正常、三层能力、最近工单/调用/决策、系统组成（工具+子智能体） |
| 智能问答 | `/chat.html` | 主入口：对话 + 分支/耗时/来源/工单/识别结论全展示 |
| 拍照报修 | `/repair.html` | 能看：上传照片 → 识别（带置信条）→ 自助方案或建单；置信度低时可"确认后建单" |
| 工单管理 | `/tickets.html` | 能办：按状态/类型筛选、看详情与流转历史、推进状态（只有管理员看得到按钮，服务端也会拦） |
| 资助资格判定 | `/decide.html` | 能算：表单（字段由后端下发）→ 符合/暂不符合/缺信息 + 互斥 + 时间线 + 政策出处 |
| 知识库与政策 | `/kb.html` | 依据：BM25 检索命中与匹配度、文档清单、政策规则表 |
| 观测与评估 | `/ops.html` | 证据：指标、处理分布、调用链、决策留痕、上传记录、一键跑评估、**账号与登录记录**（管理员专属） |
| 状态页 | `/status` | 朴素表格，运维/答辩时快速看一眼各表行数 |

设计取向（与项目其余部分一致）：**朴素浅色 + 系统字体 + 原生控件 + 真表格**，
不引任何 CDN（断网也能渲染），链接悬停无视觉反馈，数字用 `tabular-nums` 对齐。

**身份来自登录账号，界面上没有"身份开关"**：顶栏只显示"当前账号 + 角色 + 退出"。
之前那版有个学生端/管理端切换按钮（存在 localStorage 里），谁都能改 —— 已经删掉，
换成真正的登录 + 服务端按角色拦截。详见下一节。

前端文件结构：

```
backend/ui/
├── login.html                    登录页（独立版式：卡片居中，不要顶栏/导航）
├── index.html / chat.html / repair.html / tickets.html / decide.html / kb.html / ops.html
└── assets/
    ├── base.css   朴素浅色的样式与令牌（圆角 6/4/3、字号阶梯、状态徽标、置信条）
    └── app.js     公共骨架：顶栏（含账号与退出）、导航（按身份过滤）、接口封装、格式化
```

界面自检（node 零依赖，只读不改）：

```bash
node backend/tools/ui_selfcheck.mjs backend/ui
# 检查：每页内联脚本语法（一处语法错=整页按钮全死）、无外网依赖、
#        没有阻塞式弹窗、CSS 注释配平、页面用到的类名都有样式
```

改完前端只要刷新浏览器即生效（服务端对静态文件做了 mtime 缓存），不用重启服务。

---

## 六·五、登录与身份（账号即身份，没有"身份开关"）

| 问题 | 这个项目怎么做的 | 为什么这么选 |
|---|---|---|
| 密码怎么存 | PBKDF2-HMAC-SHA256，每人独立随机盐，20 万次迭代，只存"盐 + 派生值" | 库文件被拷走也还原不出密码；不引第三方库（零依赖） |
| 会话怎么发 | 登录成功 → 生成随机令牌写入 `sessions` 表 → 通过 **HttpOnly + SameSite=Lax** 的 Cookie 下发 | 不用 JWT：校园系统更需要"能随时踢人下线"（改密码/停用账号即失效），会话表天然支持 |
| 身份怎么判 | 服务端每次请求用 Cookie 里的令牌查 `users` 表拿角色；页面藏按钮只是礼貌，**拦截在服务端** | 改前端不能越权（学生改工单状态 → 403，学生开 `/ops.html` → 302 弹回） |
| 谁能做什么 | 学生：看工单/问答/报修/判定/知识库；管理员：多一项"推进工单状态"，且能看观测页、跑评估、看账号与登录审计 | 角色差别只写在 `auth.can()` 一处，方便评审 |
| 防爆破 | 同一账号连续错 5 次锁 5 分钟，每次尝试都写 `login_events`（含来源 IP） | 登录审计在 `/ops.html` 里能看到，"登录失败原因"都是真数据 |
| 密码怎么发 | `seed` 随机生成初始密码 → 写服务器本地 `初始账号.txt`（600 权限），不进代码库、不进聊天记录；登录后可 `user passwd` 改 | 演示账号的密码不该出现在文档、截图或聊天里 |
| 账号怎么管 | `python3 -m backend.cli user list / add / passwd / disable / enable / del`；改密码或停用会**顺带清掉该账号的现有会话** | 一条命令就能演示"账号停用 → 立刻登不上" |

答辩时可以现场演的三件事：① 不带 Cookie 访问 `/api/stats` → 401；
② 学生账号点工单状态 → 服务端 403（不是按钮隐藏）；③ 管理员在 `/ops.html` 看到刚才那次失败登录的来源 IP。

---

## 六·六、视觉模型与密钥（为什么 key 不落明文）

「能看」这一层接的是 OpenAI 兼容的多模态接口：**地址和模型名是配置，密钥是凭据**，两样分开处理。

| 项 | 这个项目怎么做的 |
|---|---|
| 模型接入 | 读 `VISION_BASE_URL` / `VISION_MODEL` / `VISION_API_KEY`，任何 OpenAI 兼容网关都能换，`vision_plugin.py` 零改动 |
| 密钥存哪 | **加密保险箱 `keybox.py`**：密文写 `~/.campus-agent/keys/<名字>.cred`（**在项目目录之外**），代码里只有"去哪取"，没有值 |
| 本机（Windows） | 后端 `dpapi` —— 调系统 DPAPI，密文绑**这台机器 + 这个用户**；文件被拷到别处也解不开 |
| 服务器（Linux） | 后端 `systemd-creds`（用户级）—— 密文绑本机 host key（root 权限文件），拷走解不开 |
| 跨机搬运 | 后端 `passphrase` —— PBKDF2-HMAC-SHA256（20 万次迭代）+ HMAC-SHA256 流加密 + 认证标签，纯标准库实现，口令自己定 |
| 怎么取用 | `config.py` 里"环境变量 > 保险箱"，所以服务端一行不用改；`/api/health`（登录后）会回报"密钥来源：加密保险箱"+ 打码预览 |

常用命令（`keybox.py` 在项目根目录，零依赖）：

```bash
python keybox.py set VISION_API_KEY     # 存/换 key（隐藏输入，不回显、不进 shell 历史）
python keybox.py ls                     # 有哪些、用的哪个后端、打码预览（如 oc_sk…1-）
python keybox.py get VISION_API_KEY     # 打码看一眼；加 --show 才输出明文（会进终端历史，慎用）
python keybox.py rm VISION_API_KEY      # 删掉
python keybox.py test                   # 自测：本机可用后端 封 → 解 来回一致
```

两个踩过的坑（代码里都写了注释，别改回去）：

1. **网关要求客户端自报身份**：OpenCode Go 的文档要求用自己的 User-Agent（不要用通用 HTTP 库名），
   并按会话带 `x-opencode-session`。默认的 `Python-urllib` 会被它前面的 Cloudflare 直接挡掉（HTTP 403 /
   `error code: 1010`）—— 看起来像"密钥错了"，其实是请求被拒。这两个头已写进 `vision_plugin.py`。
2. **密钥不跟着项目走**：密文绑机器，所以换机器部署时要**在目标机上重新 `set` 一次**（见第七节），
   而不是把 `.cred` 文件拷过去。

想自己在这台服务器上跑本地视觉模型（不出校、断网可用）？见赛题2 文件夹里的
`09_本地视觉模型部署方案_服务器2407-70.md`（硬件实测 + 显存账 + 三方案对比 + 安装命令 + 验收清单）。

---

## 七、换一台机器部署（照抄即可）

```bash
# 本机（Windows，git-bash）：注意本机没有 rsync，用 tar 走 ssh 管道传
cd 02_参赛项目_校园办事通
tar czf - --exclude='__pycache__' --exclude='*.pyc' --exclude='data/campus.db*' . \
  | ssh <用户>@<服务器> 'mkdir -p ~/work/ict-campus-agent && tar xzf - -C ~/work/ict-campus-agent'

# 服务器：导入数据 → 自测
ssh <用户>@<服务器> 'cd ~/work/ict-campus-agent \
  && CAMPUS_STORAGE=sqlite python3 -m backend.cli seed \
  && CAMPUS_STORAGE=sqlite python3 -m backend.cli check'

# 服务器：把密钥加密存进本机保险箱（值走 ssh 管道，不明文落盘；密文不能在机器之间拷）
cat 本机临时文件 | ssh <用户>@<服务器> 'cd ~/work/ict-campus-agent \
  && python3 keybox.py set VISION_API_KEY --backend systemd-creds'

# 服务器：装成用户级服务（~/.config/systemd/user/ 不存在就先 mkdir -p）
mkdir -p ~/.config/systemd/user
# 把 campus-agent.service 放进去（内容见本机 scratch 或下方"服务文件"）
systemctl --user daemon-reload && systemctl --user enable --now campus-agent
```

服务文件要点：`WorkingDirectory` 指向项目、`ExecStart=/usr/bin/python3 -m backend.cli serve
--host 100.96.0.100 --port 21035`、`Environment=CAMPUS_STORAGE=sqlite`、`Restart=always`。
只绑定内网 IP，不要绑 `0.0.0.0`。用户级服务不需要额外权限就能读自己家目录下的保险箱
（systemd-creds 走用户管理器解密，但密文必须是在这台机器上生成的）。

---

## 八、为什么这么设计（答辩可用）

1. **零依赖**：只用 Python 标准库（sqlite3 / http.server）。服务器上没装任何包就能跑，
   答辩现场网络差也不影响 —— 这是被"插件装不上、依赖版本冲突"坑过之后的取舍。
2. **演示版与后端版共用一套业务代码**：`plugins.py`、`policy_rules.py` 只多了一个
   "存储开关"，智能体逻辑、检索算法、规则判定一行没改。换存储不该改业务。
3. **可验收**：`check` 把关键链路做成了自动门禁（现在 28 项：未登录该拦的拦住 → 登录 →
   检索/判定/建单/改状态/问答/指标/上传 → 界面各页 → 角色边界 → 退出后会话失效）。
   部署完不是"看着像好了"，而是全绿才算完 —— 这正是赛题２要求的"提交的代码要能复现"的底气。
   跑法：`python -m backend.cli check --http <地址> --user <账号> --ask-password`
   （密码走隐藏输入，不留在命令行历史里）。
4. **合规落到实现里**：决策画像入库前掩码、问题原文不落库、观测表带 `question_masked` 标记，
   配套还有 `画像合规` 评估器在测 —— 合规不是文档里的一句承诺。
