-- =====================================================================
-- schema.sql —— 数据库表结构（SQLite）
-- =====================================================================
-- 【为什么用 SQLite】
--   赛题2 的作品要能在任何环境跑起来（答辩现场、队友电脑、云服务器），
--   所以后端选 SQLite：它是 Python 标准库自带的数据库，不需要装任何软件、
--   不需要起服务进程，一个文件就是整个库，拷走就能带走数据。
--   比赛演示时用它，答辩讲"我们的数据层是真实持久化的"完全站得住。
--   如果以后要换成华为云 RDS（MySQL/PostgreSQL），表结构照抄即可，
--   只需要把 db.py 里的连接换成对应驱动 —— SQL 本身是通用的。
--
-- 【表怎么划分】按"业务实体"分，一个实体一张表：
--   kb_docs / kb_chunks   知识库：文档 + 分段（对应 AgentArts 的"知识库 + 层级分段"）
--   policies              政策规则库（对应"代码节点/自定义工具"读的规则表）
--   tickets               报修工单（对应"插件"写的业务数据）
--   ticket_events         工单状态流转记录（谁在什么时候改成了什么状态）
--   traces                观测日志（对应平台的"观测/Trace"）
--   decisions             决策记录（画像脱敏后留痕，对应"合规审计"）
--   eval_cases            评测集（对应平台的"评测集"）
--   eval_runs             每次评估的结果汇总（对应"评估报告"）
--   uploads               用户上传的照片记录（对应"对象存储 OBS"的元数据）
-- =====================================================================

-- ---------- 1. 知识库：文档 ----------
CREATE TABLE IF NOT EXISTS kb_docs (
    doc_id       TEXT PRIMARY KEY,          -- 文档编号，如 jw-01
    title        TEXT NOT NULL,             -- 文档标题，如《教务处办事指南》
    category     TEXT NOT NULL,             -- 业务分类（教务/学工/后勤/图书馆/校园卡）
    file_path    TEXT,                      -- 来源文件路径
    sha256       TEXT,                      -- 文件指纹：内容变了才知道要重新导入
    chunk_count  INTEGER NOT NULL DEFAULT 0,-- 这篇文档切成了几段
    imported_at  TEXT NOT NULL              -- 导入时间
);

-- ---------- 2. 知识库：分段 ----------
CREATE TABLE IF NOT EXISTS kb_chunks (
    chunk_id     TEXT PRIMARY KEY,          -- 片段编号，如 jw-01#1-2
    doc_id       TEXT NOT NULL,             -- 所属文档
    seq          INTEGER NOT NULL,          -- 在文档里的顺序（导出时按这个排）
    section      TEXT,                      -- 所属小节标题
    text         TEXT NOT NULL,             -- 片段正文
    char_len     INTEGER NOT NULL,          -- 字数（统计用）
    FOREIGN KEY (doc_id) REFERENCES kb_docs(doc_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_kb_chunks_doc ON kb_chunks(doc_id);
CREATE INDEX IF NOT EXISTS idx_kb_chunks_cat ON kb_chunks(doc_id, seq);

-- ---------- 3. 政策规则库 ----------
CREATE TABLE IF NOT EXISTS policies (
    policy_id        TEXT PRIMARY KEY,      -- 政策编号，如 P1
    name             TEXT NOT NULL,         -- 政策名，如 国家奖学金
    category         TEXT,                  -- 类别（奖助/学籍/毕业…）
    amount           TEXT,                  -- 金额说明（展示用文字）
    conditions_json  TEXT NOT NULL,         -- 申请条件（JSON 数组：字段/比较符/期望值/说明）
    materials_json   TEXT NOT NULL,         -- 材料清单（JSON 数组）
    deadline         TEXT,                  -- 截止时间说明
    deadline_month   INTEGER,               -- 截止月份（排序用）
    source           TEXT,                  -- 官方出处（可溯源的关键字段）
    exclusive_json   TEXT,                  -- 与哪些政策互斥（JSON 数组）
    updated_at       TEXT NOT NULL
);

-- ---------- 4. 报修工单 ----------
CREATE TABLE IF NOT EXISTS tickets (
    ticket_id    TEXT PRIMARY KEY,          -- 工单号，如 BX20260923-0001
    location     TEXT NOT NULL,             -- 故障地点
    category     TEXT NOT NULL,             -- 故障类型
    description  TEXT NOT NULL,             -- 故障描述
    urgency      TEXT DEFAULT '一般',        -- 紧急度
    status       TEXT NOT NULL,             -- 已受理/派单中/已完工/已取消
    contact      TEXT,                      -- 联系方式
    source       TEXT DEFAULT 'text',       -- 来源：text 文字报修 / photo 拍照报修
    image_path   TEXT,                      -- 照片路径（拍照报修时有）
    vision_json  TEXT,                      -- 图像理解结果（结构化留存，便于复盘）
    rating       INTEGER,                   -- 完工满意度 1-5（学生评价，未评价为 NULL）
    rating_note  TEXT,                      -- 评价文字
    rated_at     TEXT,                      -- 评价时间
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status);
CREATE INDEX IF NOT EXISTS idx_tickets_created ON tickets(created_at);

-- ---------- 5. 工单状态流转 ----------
CREATE TABLE IF NOT EXISTS ticket_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id  TEXT NOT NULL,
    old_status TEXT,
    new_status TEXT NOT NULL,
    note       TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (ticket_id) REFERENCES tickets(ticket_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_ticket_events_ticket ON ticket_events(ticket_id);

-- ---------- 6. 观测日志（一次问答一行）----------
CREATE TABLE IF NOT EXISTS traces (
    trace_id          TEXT PRIMARY KEY,
    time              TEXT NOT NULL,
    question          TEXT,                 -- 记录的问题（决策类请求已脱敏）
    question_masked   INTEGER DEFAULT 0,    -- 是否脱敏
    agent             TEXT,                 -- 由哪个子智能体处理
    branch            TEXT,                 -- 走的分支
    hit               INTEGER DEFAULT 0,    -- 知识库是否命中
    tools_json        TEXT,                 -- 调用了哪些工具
    total_ms          REAL DEFAULT 0,       -- 端到端耗时
    prompt_tokens     INTEGER DEFAULT 0,
    completion_tokens INTEGER DEFAULT 0,
    cost_cny          REAL DEFAULT 0,
    error             TEXT,
    spans_json        TEXT,                 -- 每个节点的耗时明细
    created_at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_traces_created ON traces(created_at);

-- ---------- 7. 决策记录（合规留痕）----------
CREATE TABLE IF NOT EXISTS decisions (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at     TEXT NOT NULL,
    profile_keys   TEXT,                    -- 只存"填了哪些字段"，不存具体数值
    profile_masked TEXT,                    -- 数值型字段掩码后的画像（用于复盘判定逻辑）
    eligible_json  TEXT,                    -- 判定符合条件的政策名
    blocked_json   TEXT,                    -- 判定不符合的
    need_info_json TEXT,                    -- 信息不足的
    conflicts_json TEXT,                    -- 互斥提醒
    sources_json   TEXT,                    -- 用到的政策出处
    answer_len     INTEGER DEFAULT 0        -- 回答长度（不存全文，避免把画像写进文本）
);

-- ---------- 8. 评测集与评估结果 ----------
CREATE TABLE IF NOT EXISTS eval_cases (
    case_id     TEXT PRIMARY KEY,
    category    TEXT,
    question    TEXT NOT NULL,
    payload_json TEXT,                      -- 用例全文（含期望值、画像、图片路径等）
    imported_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS eval_runs (
    run_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at     TEXT NOT NULL,
    total_cases    INTEGER,
    passed_cases   INTEGER,
    pass_rate      REAL,
    by_category_json  TEXT,
    by_evaluator_json TEXT,
    detail_json    TEXT                     -- 每条用例的结果明细
);

-- ---------- 9. 上传照片（对象存储的元数据）----------
CREATE TABLE IF NOT EXISTS uploads (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    filename    TEXT NOT NULL,
    stored_path TEXT NOT NULL,
    bytes       INTEGER,
    sha256      TEXT,
    uploaded_at TEXT NOT NULL
);

-- ---------- 10. 元数据（键值对）----------
-- 放"不属于业务实体、但要跟数据一起走"的配置，比如政策字段的中文名映射。
-- 为什么放库里：字段名映射改了要跟政策数据一起生效，
-- 放在同一份数据里才不会出现"换台机器跑，中文名对不上"的问题。
CREATE TABLE IF NOT EXISTS meta (
    k          TEXT PRIMARY KEY,
    v          TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- ---------- 11. 账号（登录用）----------
-- 密码只存"盐 + 派生值"，不存明文、也不存可逆加密：
-- 万一数据库文件被人拷走，也还原不出用户的密码（PBKDF2-HMAC-SHA256，20 万次迭代）。
-- 角色：学生 / 教师 / 维修工 / 管理员；注册后 status=pending，管理员审批并分配角色后才可登录。
CREATE TABLE IF NOT EXISTS users (
    user_id       TEXT PRIMARY KEY,          -- 登录账号（学生用学号，后勤用工号）
    name          TEXT NOT NULL,             -- 显示名（演示学生 / 后勤受理台）
    role          TEXT NOT NULL DEFAULT '学生',
    dept          TEXT,                      -- 班级 / 部门，登录后展示用
    pw_salt       TEXT NOT NULL,
    pw_hash       TEXT NOT NULL,
    iterations    INTEGER NOT NULL DEFAULT 200000,
    disabled      INTEGER NOT NULL DEFAULT 0,
    status        TEXT NOT NULL DEFAULT 'active',   -- active / pending / rejected
    created_at    TEXT NOT NULL,
    last_login_at TEXT
);

-- ---------- 11.5 账号申请（忘记密码等需要管理员处理的请求）----------
CREATE TABLE IF NOT EXISTS account_requests (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    TEXT NOT NULL,
    kind       TEXT NOT NULL,                -- reset（忘记密码）
    note       TEXT,                         -- 用户填写的说明
    status     TEXT NOT NULL DEFAULT 'pending',  -- pending / done / rejected
    created_at TEXT NOT NULL,
    handled_at TEXT,
    handled_by TEXT
);
CREATE INDEX IF NOT EXISTS idx_account_requests_status ON account_requests(status, created_at);

-- ---------- 12. 会话（登录后拿到的令牌）----------
-- 为什么会话要入库而不是只放内存：服务重启后已登录的人不该被踢出去；
-- 也方便管理员一眼看到"谁在什么时候登录过、从哪个 IP"。
CREATE TABLE IF NOT EXISTS sessions (
    token      TEXT PRIMARY KEY,             -- 随机令牌（cookie 里带的就是它）
    user_id    TEXT NOT NULL,
    client_ip  TEXT,
    user_agent TEXT,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

-- ---------- 13. 登录审计 ----------
-- 成功/失败都记一条：答辩时这是"安全与合规"这一块的实物证据。
CREATE TABLE IF NOT EXISTS login_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    TEXT NOT NULL,
    ok         INTEGER NOT NULL,
    reason     TEXT,
    client_ip  TEXT,
    created_at TEXT NOT NULL
);

-- 每条回答最多一份自愿反馈。只在正式试用组中记录去重用的不可读标识。
CREATE TABLE IF NOT EXISTS answer_feedback (
    trace_id    TEXT PRIMARY KEY REFERENCES traces(trace_id) ON DELETE CASCADE,
    cohort      TEXT NOT NULL CHECK(cohort IN ('pilot','demo','other')),
    participant TEXT,
    role        TEXT NOT NULL,
    outcome     TEXT NOT NULL CHECK(outcome IN ('resolved','unresolved')),
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_feedback_time ON answer_feedback(created_at);
