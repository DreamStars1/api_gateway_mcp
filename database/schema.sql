-- OpenAPI-MCP-Gateway 数据库结构定义
-- SQLite 数据库，用于本地开发环境

-- 0. 项目表
CREATE TABLE IF NOT EXISTS api_projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,               -- 项目名，如 "default", "java-core", "py-account"
    doc_source_type TEXT NOT NULL DEFAULT 'swagger_resources', -- 文档来源类型
    doc_format TEXT NOT NULL DEFAULT 'openapi_3', -- 文档格式
    parse_profile TEXT NOT NULL DEFAULT 'lenient', -- 解析策略
    doc_base_url TEXT,                       -- 文档基础地址
    openapi_url TEXT,                        -- openapi.json 地址
    source_config_json TEXT,                 -- 扩展 JSON 配置
    default_module_name TEXT,                -- openapi_json 默认模块名（可空则回退全局配置）
    snapshot_history_keep INTEGER DEFAULT 10, -- 每项目-模块保留快照条数
    notification_template_key TEXT DEFAULT 'simple_default', -- 通知模板键（当前仅 simple_default）
    is_active BOOLEAN DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 1. API 模块表
CREATE TABLE IF NOT EXISTS api_modules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_name TEXT NOT NULL DEFAULT 'default', -- 项目名
    name TEXT NOT NULL,                     -- 模块名，如 "core", "aireport"
    is_active BOOLEAN DEFAULT 1,             -- 是否活跃（1=活跃，0=不活跃），系统判定是否能从swagger查询到该模块
    last_check_time DATETIME,                -- 最后检查时间
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    -- 🔒 核心字段: 人工准入开关
    -- 0=默认关闭 (视为不可信), 1=人工开启 (视为可信)
    -- 只有此字段为 1 时，MCP 才会暴露该模块
    manual_control BOOLEAN DEFAULT 0,             -- 手动控制是否提供服务（1=提供，0=不提供）
    UNIQUE(project_name, name),
    FOREIGN KEY (project_name) REFERENCES api_projects(name) ON DELETE CASCADE
);

-- 2. 订阅关系表（旧版；迁移后仅保留历史数据，新逻辑写入 subscribers + module_subscriptions）
CREATE TABLE IF NOT EXISTS module_subscribers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_name TEXT NOT NULL DEFAULT 'default', -- 项目名
    module_name TEXT NOT NULL,              -- 外键到 api_modules.name
    subscriber_name TEXT NOT NULL,           -- 订阅者姓名
    notification_type TEXT NOT NULL,         -- 通知类型: "email" 或 "feishu"
    notification_address TEXT NOT NULL,       -- 邮箱地址或飞书 Webhook URL
    is_active BOOLEAN DEFAULT 1,             -- 是否活跃
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 2b. 全局订阅者档案（人）
CREATE TABLE IF NOT EXISTS subscribers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    notification_type TEXT NOT NULL CHECK(notification_type IN ('email', 'feishu')),
    notification_address TEXT NOT NULL,
    is_active BOOLEAN DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(notification_type, notification_address)
);

-- 2c. 订阅关系（项目 + 模块 + 订阅者）
CREATE TABLE IF NOT EXISTS module_subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_name TEXT NOT NULL,
    subscriber_id INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
    module_name TEXT NOT NULL,
    is_active BOOLEAN DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(project_name, subscriber_id, module_name)
);

-- 2d. 一次性迁移标记（避免每次启动从旧表 ``module_subscribers`` 重复灌入新表）
CREATE TABLE IF NOT EXISTS schema_migrations (
    name TEXT PRIMARY KEY
);

-- 3. Swagger 快照表（只存最新版）
-- 每个模块永远只保留一行记录（最新版）
CREATE TABLE IF NOT EXISTS api_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_name TEXT NOT NULL DEFAULT 'default', -- 项目名
    module_name TEXT NOT NULL,               -- 模块名
    content_json TEXT NOT NULL,              -- 完整的 Swagger JSON
    content_hash TEXT NOT NULL,              -- MD5 指纹，用于快速判断是否有变更
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(project_name, module_name)
);

-- 3b. Swagger 快照历史表（保留最近 N 次，当前策略 N=10）
CREATE TABLE IF NOT EXISTS api_snapshot_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_name TEXT NOT NULL DEFAULT 'default',
    module_name TEXT NOT NULL,
    content_json TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_snapshot_history_project_module_created
    ON api_snapshot_history (project_name, module_name, created_at DESC, id DESC);

-- 4. 变更日志表（归档变动记录）
-- 结构化变更事实为主，文本 diff 作为展示缓存
CREATE TABLE IF NOT EXISTS change_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_name TEXT NOT NULL DEFAULT 'default', -- 项目名
    module_name TEXT NOT NULL,               -- 模块名
    source TEXT NOT NULL DEFAULT 'auto_detection', -- 日志来源: auto_detection / manual_snapshot_compare
    compare_from_snapshot_id INTEGER,        -- 手动比较来源快照 ID
    compare_to_snapshot_id INTEGER,          -- 手动比较目标快照 ID
    change_report_json TEXT NOT NULL DEFAULT '{}', -- 结构化变更数据（JSON 字符串）
    diff_content TEXT NOT NULL,              -- 变更报告（文本格式），包含变更类型、变更详情等
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    CHECK(source IN ('auto_detection', 'manual_snapshot_compare')),
    CHECK(
        (source = 'manual_snapshot_compare' AND compare_from_snapshot_id IS NOT NULL AND compare_to_snapshot_id IS NOT NULL)
        OR source = 'auto_detection'
    )
);

-- 5. 结构化任务/请求日志表
CREATE TABLE IF NOT EXISTS task_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL,                   -- scheduled_task / http_request
    name TEXT NOT NULL,                       -- 任务名或请求标识
    status TEXT NOT NULL DEFAULT 'started',   -- started / success / failed
    started_at DATETIME NOT NULL,             -- UTC 时间
    finished_at DATETIME,
    summary TEXT,
    error_message TEXT,
    context TEXT,                             -- JSON 字符串
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_task_logs_started_at
    ON task_logs (started_at);

CREATE INDEX IF NOT EXISTS idx_task_logs_category_name
    ON task_logs (category, name);


-- 数据量小，不创建索引
