-- OpenAPI-MCP-Gateway 数据库结构定义
-- SQLite 数据库，用于本地开发环境

-- 1. API 模块表
CREATE TABLE IF NOT EXISTS api_modules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,              -- 模块名，如 "core", "aireport"
    is_active BOOLEAN DEFAULT 1,             -- 是否活跃（1=活跃，0=不活跃），系统判定是否能从swagger查询到该模块
    last_check_time DATETIME,                -- 最后检查时间
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    -- 🔒 核心字段: 人工准入开关
    -- 0=默认关闭 (视为不可信), 1=人工开启 (视为可信)
    -- 只有此字段为 1 时，MCP 才会暴露该模块
    manual_control BOOLEAN DEFAULT 0              -- 手动控制是否提供服务（1=提供，0=不提供）
);

-- 2. 订阅关系表
CREATE TABLE IF NOT EXISTS module_subscribers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module_name TEXT NOT NULL,              -- 外键到 api_modules.name
    subscriber_name TEXT NOT NULL,           -- 订阅者姓名
    notification_type TEXT NOT NULL,         -- 通知类型: "email" 或 "feishu"
    notification_address TEXT NOT NULL,       -- 邮箱地址或飞书 Webhook URL
    is_active BOOLEAN DEFAULT 1,             -- 是否活跃
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (module_name) REFERENCES api_modules(name) ON DELETE CASCADE
);

-- 3. Swagger 快照表（只存最新版）
-- 每个模块永远只保留一行记录（最新版）
CREATE TABLE IF NOT EXISTS api_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module_name TEXT NOT NULL UNIQUE,        -- 模块名（唯一约束，保证每个模块只有一行）
    content_json TEXT NOT NULL,              -- 完整的 Swagger JSON
    content_hash TEXT NOT NULL,              -- MD5 指纹，用于快速判断是否有变更
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (module_name) REFERENCES api_modules(name) ON DELETE CASCADE
);

-- 4. 变更日志表（归档变动记录）
-- 只存储变更内容（Diff Report），不存储完整 JSON，节省空间
CREATE TABLE IF NOT EXISTS change_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module_name TEXT NOT NULL,               -- 模块名
    diff_content TEXT NOT NULL,              -- 变更报告（文本格式），包含变更类型、变更详情等
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (module_name) REFERENCES api_modules(name) ON DELETE CASCADE
);


-- 数据量小，不创建索引
