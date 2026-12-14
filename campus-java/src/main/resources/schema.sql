-- 校园办事通 · 业务库表结构（SQLite，幂等建表）
-- 时间统一存 TEXT（yyyy-MM-dd HH:mm:ss）

CREATE TABLE IF NOT EXISTS sys_user (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    password      TEXT NOT NULL,
    name          TEXT NOT NULL,
    dept          TEXT NOT NULL DEFAULT '',
    role          TEXT NOT NULL DEFAULT '学生',
    status        TEXT NOT NULL DEFAULT 'pending',   -- pending / active / rejected
    reject_reason TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL,
    last_login_at TEXT NOT NULL DEFAULT '',
    avatar        TEXT NOT NULL DEFAULT '',
    gender        TEXT NOT NULL DEFAULT '',
    student_no    TEXT NOT NULL DEFAULT '',
    class_name    TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS account_request (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    username   TEXT NOT NULL,
    type       TEXT NOT NULL DEFAULT 'reset',
    note       TEXT NOT NULL DEFAULT '',
    status     TEXT NOT NULL DEFAULT 'pending',      -- pending / done / rejected
    created_at TEXT NOT NULL,
    handled_by TEXT NOT NULL DEFAULT '',
    handled_at TEXT NOT NULL DEFAULT ''
);

-- 事项模板：办事大厅里可发起的所有服务
CREATE TABLE IF NOT EXISTS service_item (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    code           TEXT NOT NULL UNIQUE,
    name           TEXT NOT NULL,
    category       TEXT NOT NULL DEFAULT '教务',
    department     TEXT NOT NULL DEFAULT '',
    summary        TEXT NOT NULL DEFAULT '',
    description    TEXT NOT NULL DEFAULT '',
    fields_json    TEXT NOT NULL DEFAULT '[]',       -- 表单字段定义
    materials_json TEXT NOT NULL DEFAULT '[]',       -- 材料清单定义
    sla            TEXT NOT NULL DEFAULT '1 个工作日',
    keywords       TEXT NOT NULL DEFAULT '',         -- 智能匹配关键词，逗号分隔
    sort_no        INTEGER NOT NULL DEFAULT 0,
    active         INTEGER NOT NULL DEFAULT 1,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);

-- 申请单（事项实例）
CREATE TABLE IF NOT EXISTS application (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    app_no        TEXT NOT NULL UNIQUE,
    service_code  TEXT NOT NULL,
    service_name  TEXT NOT NULL,
    category      TEXT NOT NULL DEFAULT '',
    department    TEXT NOT NULL DEFAULT '',
    owner_id      TEXT NOT NULL,
    owner_name    TEXT NOT NULL DEFAULT '',
    owner_dept    TEXT NOT NULL DEFAULT '',
    form_json     TEXT NOT NULL DEFAULT '{}',
    materials_json TEXT NOT NULL DEFAULT '[]',
    status        TEXT NOT NULL DEFAULT '待审批',     -- 待审批 / 办理中 / 已完成 / 已驳回 / 已撤销
    handler       TEXT NOT NULL DEFAULT '',
    result        TEXT NOT NULL DEFAULT '',
    reject_reason TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL,
    completed_at  TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS application_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    app_no      TEXT NOT NULL,
    from_status TEXT NOT NULL DEFAULT '',
    to_status   TEXT NOT NULL,
    action      TEXT NOT NULL DEFAULT '',
    note        TEXT NOT NULL DEFAULT '',
    operator    TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS login_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    username   TEXT NOT NULL,
    role       TEXT NOT NULL DEFAULT '',
    success    INTEGER NOT NULL DEFAULT 0,
    reason     TEXT NOT NULL DEFAULT '',
    ip         TEXT NOT NULL DEFAULT '',
    user_agent TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_service_category ON service_item(category);
CREATE INDEX IF NOT EXISTS idx_app_owner ON application(owner_id);
CREATE INDEX IF NOT EXISTS idx_app_status ON application(status);
CREATE INDEX IF NOT EXISTS idx_app_log_no ON application_log(app_no);
CREATE INDEX IF NOT EXISTS idx_request_status ON account_request(status);
CREATE INDEX IF NOT EXISTS idx_login_log_time ON login_log(created_at);

CREATE TABLE IF NOT EXISTS application_draft (
    owner_id TEXT NOT NULL,
    service_code TEXT NOT NULL,
    form_json TEXT NOT NULL,
    revision TEXT NOT NULL,
    saved_at TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    PRIMARY KEY(owner_id, service_code)
);
