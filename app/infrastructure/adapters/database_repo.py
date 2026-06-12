"""数据库仓库实现

SQLite 数据库操作，实现模块管理功能。
"""

import json
import logging
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime
from typing import Any, cast

from app.domain.models.module import Module
from app.infrastructure.adapters.log_repo import SQLiteLogRepository
from app.infrastructure.config import settings


class DatabaseRepository:
    """数据库仓库

    负责 SQLite 数据库的 CRUD 操作。
    所有面向 MCP 的查询必须强制附加条件: WHERE is_active = 1 AND manual_control = 1
    确保 LLM 永远不会接触到未经人工审核的"垃圾接口"。

    Attributes:
        db_path: 数据库文件路径
    """

    def __init__(self, db_path: str):
        """初始化数据库仓库

        Args:
            db_path: 数据库文件路径

        Raises:
            FileNotFoundError: 如果 schema.sql 文件不存在
            sqlite3.Error: 如果数据库初始化失败
        """
        self.db_path = db_path
        self.default_project_name = settings.default_project_name

        # 初始化数据库结构
        self._init_database()

    def _init_database(self) -> None:
        """初始化数据库结构

        读取 database/schema.sql 并执行，如果表已存在则跳过。
        """
        schema_path = settings.project_root / "database" / "schema.sql"

        if not schema_path.exists():
            raise FileNotFoundError(f"Schema file not found: {schema_path}")

        with open(schema_path, encoding="utf-8") as f:
            schema_sql = f.read()

        # 执行 SQL（IF NOT EXISTS 会跳过已存在的表）
        # SQLite 的 executescript 支持多语句，但需要确保语句以分号分隔
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.executescript(schema_sql)
            self._migrate_project_schema(cursor)
            self._migrate_subscriber_schema(cursor)
            self._migrate_log_schema(cursor)
            self._ensure_default_project(cursor)
            conn.commit()
        finally:
            conn.close()

    def _migrate_log_schema(self, cursor: sqlite3.Cursor) -> None:
        """确保结构化日志表及索引存在。"""
        SQLiteLogRepository._ensure_table(cursor)

    def _migrate_project_schema(self, cursor: sqlite3.Cursor) -> None:
        """迁移旧表结构，补齐项目维度字段。"""
        self._add_column_if_not_exists(
            cursor, "api_modules", "project_name", "TEXT NOT NULL DEFAULT 'default'"
        )
        self._add_column_if_not_exists(
            cursor, "api_snapshots", "project_name", "TEXT NOT NULL DEFAULT 'default'"
        )
        self._add_column_if_not_exists(
            cursor, "change_logs", "project_name", "TEXT NOT NULL DEFAULT 'default'"
        )
        self._add_column_if_not_exists(
            cursor, "module_subscribers", "project_name", "TEXT NOT NULL DEFAULT 'default'"
        )
        self._ensure_api_modules_composite_unique(cursor)
        self._ensure_api_snapshots_composite_unique(cursor)
        self._ensure_snapshot_history_table(cursor)
        self._ensure_change_logs_v2(cursor)
        self._ensure_api_projects_template_columns(cursor)

    @staticmethod
    def _ensure_api_projects_template_columns(cursor: sqlite3.Cursor) -> None:
        """补齐项目接入模板相关列（默认模块名、快照保留条数、通知模板键）。"""
        DatabaseRepository._add_column_if_not_exists(
            cursor, "api_projects", "default_module_name", "TEXT"
        )
        DatabaseRepository._add_column_if_not_exists(
            cursor, "api_projects", "snapshot_history_keep", "INTEGER DEFAULT 10"
        )
        DatabaseRepository._add_column_if_not_exists(
            cursor, "api_projects", "notification_template_key", "TEXT DEFAULT 'simple_default'"
        )

    @staticmethod
    def _table_sql(cursor: sqlite3.Cursor, table_name: str) -> str:
        """读取 SQLite 表定义 SQL。"""
        cursor.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?",
            (table_name,),
        )
        row = cursor.fetchone()
        if not row or not row[0]:
            return ""
        return str(row[0]).lower()

    def _ensure_api_modules_composite_unique(self, cursor: sqlite3.Cursor) -> None:
        """确保 api_modules 使用 (project_name, name) 复合唯一约束。

        旧版本可能存在 UNIQUE(name) 约束，导致不同项目同名模块插入失败。
        该方法会在检测到旧约束时重建表结构并迁移数据。
        """
        table_sql = self._table_sql(cursor, "api_modules")
        if "unique(project_name, name)" in table_sql:
            return

        cursor.execute("PRAGMA table_info(api_modules)")
        columns = {row[1] for row in cursor.fetchall()}
        has_manual_control = "manual_control" in columns
        has_last_check_time = "last_check_time" in columns
        has_created_at = "created_at" in columns
        has_updated_at = "updated_at" in columns

        cursor.execute("DROP TABLE IF EXISTS api_modules_new")
        cursor.execute(
            """
            CREATE TABLE api_modules_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_name TEXT NOT NULL DEFAULT 'default',
                name TEXT NOT NULL,
                is_active BOOLEAN DEFAULT 1,
                last_check_time DATETIME,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                manual_control BOOLEAN DEFAULT 0,
                UNIQUE(project_name, name),
                FOREIGN KEY (project_name) REFERENCES api_projects(name) ON DELETE CASCADE
            )
            """
        )

        last_check_expr = "last_check_time" if has_last_check_time else "NULL"
        created_expr = "created_at" if has_created_at else "CURRENT_TIMESTAMP"
        updated_expr = "updated_at" if has_updated_at else "CURRENT_TIMESTAMP"
        manual_expr = "manual_control" if has_manual_control else "0"
        cursor.execute(
            f"""
            INSERT OR REPLACE INTO api_modules_new (
                project_name, name, is_active, last_check_time, created_at, updated_at, manual_control
            )
            SELECT
                COALESCE(project_name, 'default'),
                name,
                COALESCE(is_active, 1),
                {last_check_expr},
                {created_expr},
                {updated_expr},
                COALESCE({manual_expr}, 0)
            FROM api_modules
            """
        )
        cursor.execute("DROP TABLE api_modules")
        cursor.execute("ALTER TABLE api_modules_new RENAME TO api_modules")

    def _ensure_api_snapshots_composite_unique(self, cursor: sqlite3.Cursor) -> None:
        """确保 ``api_snapshots`` 使用 ``(project_name, module_name)`` 复合唯一约束。

        旧版本可能仅有 ``UNIQUE(module_name)``（或等价唯一索引）。在多项目均使用
        ``module_name='default'`` 时，``INSERT OR REPLACE`` 会按该唯一键替换**同一物理行**，
        导致 ``change_logs`` 按 ``project_name`` 追加而快照行被其它项目覆盖——表现为
        「有基线日志、按项目查无快照」。检测到旧约束时重建表并迁移数据。
        """
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'api_snapshots'"
        )
        if not cursor.fetchone():
            return

        table_sql = self._table_sql(cursor, "api_snapshots")
        if "unique(project_name, module_name)" in table_sql:
            return

        cursor.execute("PRAGMA table_info(api_snapshots)")
        columns = {row[1] for row in cursor.fetchall()}
        has_project_name = "project_name" in columns
        project_expr = "COALESCE(project_name, 'default')" if has_project_name else "'default'"

        cursor.execute("DROP TABLE IF EXISTS api_snapshots_new")
        cursor.execute(
            """
            CREATE TABLE api_snapshots_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_name TEXT NOT NULL DEFAULT 'default',
                module_name TEXT NOT NULL,
                content_json TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(project_name, module_name)
            )
            """
        )
        cursor.execute(
            f"""
            INSERT INTO api_snapshots_new (
                project_name, module_name, content_json, content_hash, updated_at
            )
            SELECT
                {project_expr},
                module_name,
                content_json,
                content_hash,
                updated_at
            FROM api_snapshots
            """
        )
        cursor.execute("DROP TABLE api_snapshots")
        cursor.execute("ALTER TABLE api_snapshots_new RENAME TO api_snapshots")

    @staticmethod
    def _ensure_snapshot_history_table(cursor: sqlite3.Cursor) -> None:
        """确保快照历史表与索引存在，并从旧快照表回填一次。"""
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS api_snapshot_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_name TEXT NOT NULL DEFAULT 'default',
                module_name TEXT NOT NULL,
                content_json TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_snapshot_history_project_module_created
            ON api_snapshot_history (project_name, module_name, created_at DESC, id DESC)
            """
        )
        cursor.execute("SELECT COUNT(*) FROM api_snapshot_history")
        row = cursor.fetchone()
        history_count = int(row[0]) if row else 0
        if history_count == 0:
            cursor.execute(
                """
                INSERT INTO api_snapshot_history (project_name, module_name, content_json, content_hash, created_at)
                SELECT project_name, module_name, content_json, content_hash, COALESCE(updated_at, datetime('now'))
                FROM api_snapshots
                """
            )

    @staticmethod
    def _build_legacy_change_report_json(diff_content: str) -> str:
        """为旧文本日志构造最小结构化内容。"""
        report = {
            "stats": {
                "added": 0,
                "removed": 0,
                "modified": 0,
                "other": 0,
                "total": 0,
            },
            "highlights": [],
            "detail_quality": "legacy_incomplete",
            "legacy_diff_preview": [line.strip() for line in diff_content.split("\n") if line.strip()][:8],
        }
        return json.dumps(report, ensure_ascii=False)

    def _ensure_change_logs_v2(self, cursor: sqlite3.Cursor) -> None:
        """确保 ``change_logs`` 具备结构化字段与来源约束。"""
        cursor.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'change_logs'")
        if not cursor.fetchone():
            return

        cursor.execute("PRAGMA table_info(change_logs)")
        columns = {row[1] for row in cursor.fetchall()}
        if {
            "project_name",
            "source",
            "compare_from_snapshot_id",
            "compare_to_snapshot_id",
            "change_report_json",
            "diff_content",
            "created_at",
        }.issubset(columns):
            return
        has_project_name = "project_name" in columns
        has_source = "source" in columns
        has_from_id = "compare_from_snapshot_id" in columns
        has_to_id = "compare_to_snapshot_id" in columns
        has_report_json = "change_report_json" in columns

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS change_logs_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_name TEXT NOT NULL DEFAULT 'default',
                module_name TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'auto_detection',
                compare_from_snapshot_id INTEGER,
                compare_to_snapshot_id INTEGER,
                change_report_json TEXT NOT NULL DEFAULT '{}',
                diff_content TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                CHECK(source IN ('auto_detection', 'manual_snapshot_compare')),
                CHECK(
                    (source = 'manual_snapshot_compare' AND compare_from_snapshot_id IS NOT NULL AND compare_to_snapshot_id IS NOT NULL)
                    OR source = 'auto_detection'
                )
            )
            """
        )
        cursor.execute("DELETE FROM change_logs_new")

        select_columns = [
            "id",
            "module_name",
            "diff_content",
            "created_at",
            "project_name" if has_project_name else "'default' AS project_name",
            "source" if has_source else "'auto_detection' AS source",
            "compare_from_snapshot_id" if has_from_id else "NULL AS compare_from_snapshot_id",
            "compare_to_snapshot_id" if has_to_id else "NULL AS compare_to_snapshot_id",
            "change_report_json" if has_report_json else "NULL AS change_report_json",
        ]
        cursor.execute(
            f"""
            SELECT {", ".join(select_columns)}
            FROM change_logs
            ORDER BY id
            """
        )
        rows = cursor.fetchall()
        for row in rows:
            source = str(row[5] or "auto_detection")
            from_id = row[6]
            to_id = row[7]
            if source not in ("auto_detection", "manual_snapshot_compare"):
                source = "auto_detection"
            if source == "manual_snapshot_compare" and (from_id is None or to_id is None):
                source = "auto_detection"
                from_id = None
                to_id = None
            report_json = str(row[8] or "").strip()
            if not report_json:
                report_json = self._build_legacy_change_report_json(str(row[2] or ""))
            cursor.execute(
                """
                INSERT INTO change_logs_new (
                    id, project_name, module_name, source, compare_from_snapshot_id, compare_to_snapshot_id,
                    change_report_json, diff_content, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(row[0]),
                    str(row[4] or "default"),
                    str(row[1]),
                    source,
                    from_id,
                    to_id,
                    report_json,
                    str(row[2] or ""),
                    row[3],
                ),
            )

        cursor.execute("DROP TABLE change_logs")
        cursor.execute("ALTER TABLE change_logs_new RENAME TO change_logs")

    @staticmethod
    def _add_column_if_not_exists(
        cursor: sqlite3.Cursor,
        table_name: str,
        column_name: str,
        definition: str,
    ) -> None:
        """按需添加列。"""
        cursor.execute(f"PRAGMA table_info({table_name})")
        columns = {row[1] for row in cursor.fetchall()}
        if column_name not in columns:
            cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}")

    def _ensure_default_project(self, cursor: sqlite3.Cursor) -> None:
        """确保默认项目存在。"""
        cursor.execute(
            """
            INSERT OR IGNORE INTO api_projects (name, doc_source_type, doc_format, parse_profile, is_active)
            VALUES (?, 'swagger_resources', 'openapi_3', 'lenient', 1)
            """,
            (self.default_project_name,),
        )

    @staticmethod
    def _table_exists(cursor: sqlite3.Cursor, table_name: str) -> bool:
        """判断表是否已存在。"""
        cursor.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ? LIMIT 1",
            (table_name,),
        )
        return cursor.fetchone() is not None

    _SUBSCRIBER_SPLIT_MIGRATION_NAME = "subscriber_split_v1"

    def _migrate_subscriber_schema(self, cursor: sqlite3.Cursor) -> None:
        """创建 subscribers / module_subscriptions 并将 ``module_subscribers`` 数据迁入。

        在同一 savepoint 内完成；失败则回滚至迁移前状态。
        迁移成功后写入 ``schema_migrations``，之后启动**不再**从旧表重复导入，以免
        覆盖用户在新表中的删除等操作。

        Raises:
            sqlite3.Error: 迁移执行失败时。
        """
        conn = cursor.connection
        conn.execute("SAVEPOINT sp_subscriber_migrate")
        try:
            if not self._table_exists(cursor, "subscribers"):
                cursor.execute(
                    """
                    CREATE TABLE subscribers (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL,
                        notification_type TEXT NOT NULL CHECK(notification_type IN ('email', 'feishu')),
                        notification_address TEXT NOT NULL,
                        is_active BOOLEAN DEFAULT 1,
                        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(notification_type, notification_address)
                    )
                    """
                )
            if not self._table_exists(cursor, "module_subscriptions"):
                cursor.execute(
                    """
                    CREATE TABLE module_subscriptions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_name TEXT NOT NULL,
                        subscriber_id INTEGER NOT NULL REFERENCES subscribers(id) ON DELETE CASCADE,
                        module_name TEXT NOT NULL,
                        is_active BOOLEAN DEFAULT 1,
                        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(project_name, subscriber_id, module_name)
                    )
                    """
                )

            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    name TEXT PRIMARY KEY
                )
                """
            )
            cursor.execute(
                "SELECT 1 FROM schema_migrations WHERE name = ?",
                (self._SUBSCRIBER_SPLIT_MIGRATION_NAME,),
            )
            if cursor.fetchone():
                conn.execute("RELEASE sp_subscriber_migrate")
                return

            if not self._table_exists(cursor, "module_subscribers"):
                cursor.execute(
                    "INSERT OR IGNORE INTO schema_migrations (name) VALUES (?)",
                    (self._SUBSCRIBER_SPLIT_MIGRATION_NAME,),
                )
                conn.execute("RELEASE sp_subscriber_migrate")
                return

            cursor.execute("SELECT COUNT(*) FROM module_subscribers")
            count_row = cursor.fetchone()
            old_count = int(count_row[0]) if count_row else 0
            if old_count == 0:
                cursor.execute(
                    "INSERT OR IGNORE INTO schema_migrations (name) VALUES (?)",
                    (self._SUBSCRIBER_SPLIT_MIGRATION_NAME,),
                )
                conn.execute("RELEASE sp_subscriber_migrate")
                return

            cursor.execute(
                """
                SELECT project_name, module_name, subscriber_name, notification_type,
                       notification_address, is_active, created_at
                FROM module_subscribers
                ORDER BY id
                """
            )
            for (
                project_name,
                module_name,
                subscriber_name,
                notification_type,
                notification_address,
                is_active,
                created_at,
            ) in cursor.fetchall():
                ia = int(bool(is_active))
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO subscribers (
                        name, notification_type, notification_address, is_active, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, COALESCE(?, datetime('now')), datetime('now'))
                    """,
                    (
                        subscriber_name,
                        notification_type,
                        notification_address,
                        ia,
                        created_at,
                    ),
                )
                cursor.execute(
                    """
                    SELECT id FROM subscribers
                    WHERE notification_type = ? AND notification_address = ?
                    """,
                    (notification_type, notification_address),
                )
                sid_row = cursor.fetchone()
                if not sid_row:
                    raise sqlite3.IntegrityError(
                        "迁移失败：无法在 subscribers 中解析 subscriber_id"
                    )
                subscriber_id = int(sid_row[0])
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO module_subscriptions (
                        project_name, subscriber_id, module_name, is_active, created_at
                    )
                    VALUES (?, ?, ?, ?, COALESCE(?, datetime('now')))
                    """,
                    (project_name, subscriber_id, module_name, ia, created_at),
                )

            cursor.execute(
                "INSERT OR IGNORE INTO schema_migrations (name) VALUES (?)",
                (self._SUBSCRIBER_SPLIT_MIGRATION_NAME,),
            )
            conn.execute("RELEASE sp_subscriber_migrate")
        except Exception:
            conn.execute("ROLLBACK TO sp_subscriber_migrate")
            logging.exception("subscriber schema migration failed")
            raise

    # ========== 项目管理方法 ==========

    def list_projects(self, include_inactive: bool = False) -> list[dict[str, Any]]:
        """列出项目配置。

        Args:
            include_inactive: 是否包含停用项目，默认 ``False``。

        Returns:
            List[Dict[str, Any]]: 项目配置列表。
        """
        query = """
            SELECT name, doc_source_type, doc_format, parse_profile, doc_base_url, openapi_url,
                   source_config_json, default_module_name, snapshot_history_keep,
                   notification_template_key, is_active, created_at, updated_at
            FROM api_projects
        """
        if not include_inactive:
            query += " WHERE is_active = 1"
        query += " ORDER BY name"

        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query)
            rows = cursor.fetchall()
            projects: list[dict[str, Any]] = []
            for row in rows:
                projects.append(
                    {
                        "name": row["name"],
                        "doc_source_type": row["doc_source_type"],
                        "doc_format": row["doc_format"],
                        "parse_profile": row["parse_profile"],
                        "doc_base_url": row["doc_base_url"],
                        "openapi_url": row["openapi_url"],
                        "source_config_json": row["source_config_json"],
                        "default_module_name": row["default_module_name"],
                        "snapshot_history_keep": row["snapshot_history_keep"],
                        "notification_template_key": row["notification_template_key"],
                        "is_active": bool(row["is_active"]),
                        "created_at": row["created_at"],
                        "updated_at": row["updated_at"],
                    }
                )
            return projects
        finally:
            conn.close()

    def upsert_project(
        self,
        name: str,
        doc_source_type: str,
        doc_format: str = "openapi_3",
        parse_profile: str = "lenient",
        doc_base_url: str | None = None,
        openapi_url: str | None = None,
        source_config_json: str | None = None,
        is_active: bool = True,
        *,
        default_module_name: str | None = None,
        snapshot_history_keep: int = 10,
        notification_template_key: str = "simple_default",
    ) -> None:
        """新增或更新项目配置。

        Args:
            name: 项目名。
            doc_source_type: 文档来源类型，如 ``swagger_resources``、``openapi_json``。
            doc_format: 文档格式标识，默认 ``openapi_3``。
            parse_profile: 解析配置档位，默认 ``lenient``。
            doc_base_url: 文档服务基础地址（swagger_resources 常用）。
            openapi_url: OpenAPI 文档完整地址（openapi_json 常用）。
            source_config_json: 额外文档源配置（JSON 字符串）。
            is_active: 项目是否启用。
            default_module_name: ``openapi_json`` 默认模块名；空则运行时使用全局默认。
            snapshot_history_keep: 每项目-模块保留的快照历史条数（裁剪策略）。
            notification_template_key: 通知模板键，当前仅 ``simple_default`` 生效。
        """
        keep = max(1, min(int(snapshot_history_keep), 100))
        tmpl = (notification_template_key or "simple_default").strip() or "simple_default"
        query = """
            INSERT INTO api_projects (
                name, doc_source_type, doc_format, parse_profile, doc_base_url, openapi_url,
                source_config_json, is_active,
                default_module_name, snapshot_history_keep, notification_template_key
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                doc_source_type=excluded.doc_source_type,
                doc_format=excluded.doc_format,
                parse_profile=excluded.parse_profile,
                doc_base_url=excluded.doc_base_url,
                openapi_url=excluded.openapi_url,
                source_config_json=excluded.source_config_json,
                is_active=excluded.is_active,
                default_module_name=excluded.default_module_name,
                snapshot_history_keep=excluded.snapshot_history_keep,
                notification_template_key=excluded.notification_template_key,
                updated_at=datetime('now')
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                query,
                (
                    name,
                    doc_source_type,
                    doc_format,
                    parse_profile,
                    doc_base_url,
                    openapi_url,
                    source_config_json,
                    int(is_active),
                    default_module_name,
                    keep,
                    tmpl,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def get_project(self, name: str) -> dict[str, Any] | None:
        """按名称获取项目配置。

        Args:
            name: 项目名。

        Returns:
            Optional[Dict[str, Any]]: 项目配置；不存在时返回 ``None``。
        """
        query = """
            SELECT name, doc_source_type, doc_format, parse_profile, doc_base_url, openapi_url,
                   source_config_json, default_module_name, snapshot_history_keep,
                   notification_template_key, is_active, created_at, updated_at
            FROM api_projects
            WHERE name = ?
            LIMIT 1
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, (name,))
            row = cursor.fetchone()
            if row is None:
                return None
            return {
                "name": row["name"],
                "doc_source_type": row["doc_source_type"],
                "doc_format": row["doc_format"],
                "parse_profile": row["parse_profile"],
                "doc_base_url": row["doc_base_url"],
                "openapi_url": row["openapi_url"],
                "source_config_json": row["source_config_json"],
                "default_module_name": row["default_module_name"],
                "snapshot_history_keep": row["snapshot_history_keep"],
                "notification_template_key": row["notification_template_key"],
                "is_active": bool(row["is_active"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
        finally:
            conn.close()

    def set_project_active(self, name: str, is_active: bool) -> int:
        """启用或停用项目。

        Args:
            name: 项目名。
            is_active: 是否启用。

        Returns:
            int: 受影响行数。
        """
        if name == self.default_project_name and not is_active:
            raise ValueError("默认项目 default 不允许停用")
        query = "UPDATE api_projects SET is_active = ?, updated_at = datetime('now') WHERE name = ?"
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (int(is_active), name))
            conn.commit()
            return cursor.rowcount
        finally:
            conn.close()

    def delete_project(self, name: str) -> int:
        """删除项目及其关联数据。

        Args:
            name: 项目名。

        Returns:
            int: 删除项目记录数。
        """
        if name == self.default_project_name:
            raise ValueError("默认项目 default 不允许删除")
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM api_modules WHERE project_name = ?", (name,))
            cursor.execute("DELETE FROM api_snapshots WHERE project_name = ?", (name,))
            cursor.execute("DELETE FROM api_snapshot_history WHERE project_name = ?", (name,))
            cursor.execute("DELETE FROM change_logs WHERE project_name = ?", (name,))
            cursor.execute("DELETE FROM module_subscribers WHERE project_name = ?", (name,))
            cursor.execute("DELETE FROM module_subscriptions WHERE project_name = ?", (name,))
            cursor.execute("DELETE FROM api_projects WHERE name = ?", (name,))
            conn.commit()
            return cursor.rowcount
        finally:
            conn.close()

    def get_modules(
        self, include_inactive: bool = False, project_name: str | None = None
    ) -> list[Module]:
        """查询模块列表

        Args:
            include_inactive: 如果为 True，返回所有模块；如果为 False，只返回活跃且提供服务的模块
            project_name: 项目名，默认为配置中的 default 项目

        Returns:
            List[Module]: 模块列表

        Note:
            默认只返回 is_active=1 AND manual_control=1 的模块（MCP 查询）
        """
        target_project = project_name or self.default_project_name
        if include_inactive:
            query = """
                SELECT name, is_active, manual_control, last_check_time, created_at, updated_at
                FROM api_modules
                WHERE project_name = ?
            """
            params = (target_project,)
        else:
            # MCP 查询：只返回活跃且提供服务的模块
            query = """
                SELECT name, is_active, manual_control, last_check_time, created_at, updated_at 
                FROM api_modules 
                WHERE project_name = ? AND is_active = 1 AND manual_control = 1
            """
            params = (target_project,)

        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, params)
            rows = cursor.fetchall()

            modules = []
            for row in rows:
                modules.append(
                    Module(
                        name=row["name"],
                        is_active=bool(row["is_active"]),
                        manual_control=bool(row["manual_control"]),
                        last_check_time=self._parse_datetime(row["last_check_time"]),
                        created_at=self._parse_datetime(row["created_at"]),
                        updated_at=self._parse_datetime(row["updated_at"]),
                    )
                )

            return modules
        finally:
            conn.close()

    def insert_module(
        self,
        name: str,
        is_active: bool = True,
        manual_control: bool = False,
        project_name: str | None = None,
    ) -> None:
        """插入新模块

        Args:
            name: 模块名称
            is_active: 是否活跃，默认为 True
            manual_control: 是否提供服务，默认为 False（新发现的模块默认不提供服务）
            project_name: 项目名，默认为配置中的 default 项目

        Raises:
            sqlite3.IntegrityError: 如果模块名称已存在
        """
        target_project = project_name or self.default_project_name
        query = """
            INSERT INTO api_modules (project_name, name, is_active, manual_control, last_check_time)
            VALUES (?, ?, ?, ?, datetime('now'))
            ON CONFLICT(project_name, name) DO UPDATE SET
                is_active=excluded.is_active,
                last_check_time=datetime('now'),
                updated_at=datetime('now')
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (target_project, name, int(is_active), int(manual_control)))
            conn.commit()
        finally:
            conn.close()

    def update_module_status(
        self, name: str, is_active: bool, project_name: str | None = None
    ) -> None:
        """更新模块活跃状态

        Args:
            name: 模块名称
            is_active: 是否活跃
            project_name: 项目名，默认为配置中的 default 项目
        """
        target_project = project_name or self.default_project_name
        query = """
            UPDATE api_modules 
            SET is_active = ?, updated_at = datetime('now')
            WHERE project_name = ? AND name = ?
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (int(is_active), target_project, name))
            conn.commit()
        finally:
            conn.close()

    def update_module_check_time(self, name: str, project_name: str | None = None) -> None:
        """更新模块最后检查时间

        Args:
            name: 模块名称
            project_name: 项目名，默认为配置中的 default 项目
        """
        target_project = project_name or self.default_project_name
        query = """
            UPDATE api_modules 
            SET last_check_time = datetime('now'), updated_at = datetime('now')
            WHERE project_name = ? AND name = ?
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (target_project, name))
            conn.commit()
        finally:
            conn.close()

    def get_module_by_name(self, name: str, project_name: str | None = None) -> Module | None:
        """根据名称查询模块

        Args:
            name: 模块名称
            project_name: 项目名，默认为配置中的 default 项目

        Returns:
            Optional[Module]: 模块对象，如果不存在则返回 None
        """
        target_project = project_name or self.default_project_name
        query = """
            SELECT name, is_active, manual_control, last_check_time, created_at, updated_at
            FROM api_modules
            WHERE project_name = ? AND name = ?
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, (target_project, name))
            row = cursor.fetchone()

            if row is None:
                return None

            return Module(
                name=row["name"],
                is_active=bool(row["is_active"]),
                manual_control=bool(row["manual_control"]),
                last_check_time=self._parse_datetime(row["last_check_time"]),
                created_at=self._parse_datetime(row["created_at"]),
                updated_at=self._parse_datetime(row["updated_at"]),
            )
        finally:
            conn.close()

    def update_manual_control(
        self, name: str, enabled: bool, project_name: str | None = None
    ) -> None:
        """更新人工控制状态（开启/关闭服务）

        Args:
            name: 模块名称
            enabled: 是否启用服务（True=发布给 MCP，False=仅管理员可见）
            project_name: 项目名，默认为配置中的 default 项目
        """
        target_project = project_name or self.default_project_name
        query = """
            UPDATE api_modules 
            SET manual_control = ?, updated_at = datetime('now')
            WHERE project_name = ? AND name = ?
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (int(enabled), target_project, name))
            conn.commit()
        finally:
            conn.close()

    def module_exists(self, name: str, project_name: str | None = None) -> bool:
        """检查模块是否存在

        Args:
            name: 模块名称
            project_name: 项目名，默认为配置中的 default 项目

        Returns:
            bool: 如果模块存在返回 True，否则返回 False
        """
        target_project = project_name or self.default_project_name
        query = "SELECT 1 FROM api_modules WHERE project_name = ? AND name = ? LIMIT 1"
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (target_project, name))
            return cursor.fetchone() is not None
        finally:
            conn.close()

    @contextmanager
    def immediate_transaction(self) -> Generator[sqlite3.Connection, None, None]:
        """获取 ``BEGIN IMMEDIATE`` 事务连接，用于快照与变更日志的原子读写。

        避免多进程/多任务并发时双读「无快照」导致重复「首次基线」通知。

        Returns:
            Generator[sqlite3.Connection, None, None]: 生成器，与 ``Yields`` 一致。

        Yields:
            sqlite3.Connection: 已开启事务的数据库连接。
        """
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get_snapshot_hash_tx(
        self,
        conn: sqlite3.Connection,
        module_name: str,
        project_name: str | None = None,
    ) -> str | None:
        """在已有连接上读取快照哈希。

        Args:
            conn: 由 ``immediate_transaction()`` 提供的连接。
            module_name: 模块名。
            project_name: 项目名，默认使用配置中的 default 项目。

        Returns:
            Optional[str]: 无快照行时为 ``None``。
        """
        target_project = project_name or self.default_project_name
        cur = conn.cursor()
        cur.execute(
            """
            SELECT content_hash
            FROM api_snapshot_history
            WHERE project_name = ? AND module_name = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """,
            (target_project, module_name),
        )
        row = cur.fetchone()
        return row[0] if row else None

    def get_snapshot_tx(
        self,
        conn: sqlite3.Connection,
        module_name: str,
        project_name: str | None = None,
    ) -> dict[str, Any] | None:
        """在已有连接上读取快照 JSON。

        Args:
            conn: 由 ``immediate_transaction()`` 提供的连接。
            module_name: 模块名。
            project_name: 项目名，默认使用配置中的 default 项目。

        Returns:
            Optional[Dict[str, Any]]: 解析后的文档对象；无行时为 ``None``。
        """
        target_project = project_name or self.default_project_name
        cur = conn.cursor()
        cur.execute(
            """
            SELECT content_json
            FROM api_snapshot_history
            WHERE project_name = ? AND module_name = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """,
            (target_project, module_name),
        )
        row = cur.fetchone()
        if not row:
            return None
        return cast(dict[str, Any], json.loads(row[0]))

    def save_snapshot_tx(
        self,
        conn: sqlite3.Connection,
        module_name: str,
        content_json: str,
        content_hash: str,
        project_name: str | None = None,
    ) -> None:
        """在已有连接上追加快照历史并按策略裁剪。

        Args:
            conn: 由 ``immediate_transaction()`` 提供的连接。
            module_name: 模块名。
            content_json: 规范化后的 JSON 字符串。
            content_hash: 内容 MD5。
            project_name: 项目名，默认使用配置中的 default 项目。
        """
        target_project = project_name or self.default_project_name
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO api_snapshot_history (project_name, module_name, content_json, content_hash, created_at)
            VALUES (?, ?, ?, ?, datetime('now'))
            """,
            (target_project, module_name, content_json, content_hash),
        )
        keep = self._snapshot_keep_tx(conn, target_project)
        self.prune_snapshot_history_tx(conn, module_name, target_project, keep=keep)

    def _snapshot_keep_tx(self, conn: sqlite3.Connection, project_name: str) -> int:
        """在事务内读取项目的快照历史保留条数（带上下限）。"""
        cur = conn.cursor()
        cur.execute(
            "SELECT snapshot_history_keep FROM api_projects WHERE name = ?",
            (project_name,),
        )
        row = cur.fetchone()
        if not row or row[0] is None:
            return 10
        try:
            return max(1, min(int(row[0]), 100))
        except (TypeError, ValueError):
            return 10

    def get_snapshot_history_keep(self, project_name: str | None = None) -> int:
        """返回项目的快照历史保留条数（用于列表展示与 UI 上限）。

        Args:
            project_name: 项目名；``None`` 时使用默认项目。

        Returns:
            int: 限制在 ``[1, 100]``，缺省为 ``10``。
        """
        target = project_name or self.default_project_name
        proj = self.get_project(target)
        if not proj:
            return 10
        raw = proj.get("snapshot_history_keep")
        if raw is None:
            return 10
        try:
            return max(1, min(int(raw), 100))
        except (TypeError, ValueError):
            return 10

    def prune_snapshot_history_tx(
        self,
        conn: sqlite3.Connection,
        module_name: str,
        project_name: str,
        keep: int = 10,
    ) -> None:
        """在事务内裁剪快照历史，仅保留最近若干条。

        Args:
            conn: 已开启的事务连接。
            module_name: 模块名。
            project_name: 项目名。
            keep: 每个项目-模块维度保留的最新快照条数。
        """
        cur = conn.cursor()
        cur.execute(
            """
            DELETE FROM api_snapshot_history
            WHERE project_name = ? AND module_name = ?
              AND id NOT IN (
                SELECT id
                FROM api_snapshot_history
                WHERE project_name = ? AND module_name = ?
                ORDER BY created_at DESC, id DESC
                LIMIT ?
              )
            """,
            (project_name, module_name, project_name, module_name, keep),
        )

    def save_snapshot_history_tx(
        self,
        conn: sqlite3.Connection,
        module_name: str,
        content_json: str,
        content_hash: str,
        project_name: str | None = None,
    ) -> None:
        """写入一条快照历史记录（兼容别名，委托 :meth:`save_snapshot_tx`）。

        Args:
            conn: 已开启的事务连接。
            module_name: 模块名。
            content_json: 规范化后的 OpenAPI JSON 文本。
            content_hash: 内容哈希。
            project_name: 项目名；``None`` 时使用默认项目。
        """
        self.save_snapshot_tx(conn, module_name, content_json, content_hash, project_name)

    def save_change_log_tx(
        self,
        conn: sqlite3.Connection,
        module_name: str,
        diff_content: str,
        project_name: str | None = None,
        *,
        source: str = "auto_detection",
        compare_from_snapshot_id: int | None = None,
        compare_to_snapshot_id: int | None = None,
        change_report_json: str | None = None,
    ) -> int:
        """在已有连接上追加变更日志。

        Args:
            conn: 由 ``immediate_transaction()`` 提供的连接。
            module_name: 模块名。
            diff_content: 人类可读变更报告文本。
            project_name: 项目名，默认使用配置中的 default 项目。

        Returns:
            int: 新插入 ``change_logs`` 行的主键 ID。
        """
        target_project = project_name or self.default_project_name
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO change_logs (
                project_name, module_name, source, compare_from_snapshot_id, compare_to_snapshot_id,
                change_report_json, diff_content, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
            """,
            (
                target_project,
                module_name,
                source,
                compare_from_snapshot_id,
                compare_to_snapshot_id,
                change_report_json or self._build_legacy_change_report_json(diff_content),
                diff_content,
            ),
        )
        return int(cur.lastrowid or 0)

    def _parse_datetime(self, value: str | None) -> datetime | None:
        """解析 SQLite 的 DATETIME 字符串为 Python datetime 对象

        Args:
            value: SQLite DATETIME 字符串，格式为 "YYYY-MM-DD HH:MM:SS"

        Returns:
            Optional[datetime]: datetime 对象，如果 value 为 None 则返回 None
        """
        if value is None:
            return None

        try:
            # SQLite 的 DATETIME 格式: "YYYY-MM-DD HH:MM:SS"
            return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
        except (ValueError, TypeError):
            return None

    # ========== 快照管理方法 ==========

    def save_snapshot(
        self,
        module_name: str,
        content_json: str,
        content_hash: str,
        project_name: str | None = None,
    ) -> None:
        """保存模块文档快照（写历史并裁剪）。

        Args:
            module_name: 模块名
            content_json: 文档 JSON 内容（字符串格式）
            content_hash: MD5 哈希值
            project_name: 项目名，默认为配置中的 default 项目
        """
        target_project = project_name or self.default_project_name
        conn = sqlite3.connect(self.db_path)
        try:
            self.save_snapshot_tx(conn, module_name, content_json, content_hash, target_project)
            conn.commit()
        finally:
            conn.close()

    def get_snapshot(
        self, module_name: str, project_name: str | None = None
    ) -> dict[str, Any] | None:
        """获取模块文档快照

        Args:
            module_name: 模块名
            project_name: 项目名，默认为配置中的 default 项目

        Returns:
            Optional[Dict[str, Any]]: 文档 JSON 对象，如果不存在则返回 None
        """
        target_project = project_name or self.default_project_name
        query = """
            SELECT content_json
            FROM api_snapshot_history
            WHERE project_name = ? AND module_name = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 1
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (target_project, module_name))
            row = cursor.fetchone()
            if row:
                return cast(dict[str, Any], json.loads(row[0]))
            return None
        finally:
            conn.close()

    def get_snapshot_hash(self, module_name: str, project_name: str | None = None) -> str | None:
        """获取快照的哈希值

        Args:
            module_name: 模块名
            project_name: 项目名，默认为配置中的 default 项目

        Returns:
            Optional[str]: 哈希值，如果不存在则返回 None
        """
        target_project = project_name or self.default_project_name
        query = """
            SELECT content_hash
            FROM api_snapshot_history
            WHERE project_name = ? AND module_name = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 1
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (target_project, module_name))
            row = cursor.fetchone()
            if row:
                return cast(str, row[0])
            return None
        finally:
            conn.close()

    def list_snapshot_history(
        self,
        module_name: str,
        project_name: str | None = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """查询指定项目-模块的快照历史。

        Args:
            module_name: 模块名。
            project_name: 项目名；``None`` 时使用默认项目。
            limit: 最多返回条数。

        Returns:
            list[dict[str, Any]]: 每条包含 ``id``、``project_name``、``module_name``、
            ``content_hash``、``content_json``、``created_at`` 等字段，按创建时间倒序。
        """
        target_project = project_name or self.default_project_name
        query = """
            SELECT id, project_name, module_name, content_hash, content_json, created_at
            FROM api_snapshot_history
            WHERE project_name = ? AND module_name = ?
            ORDER BY created_at DESC, id DESC
            LIMIT ?
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, (target_project, module_name, limit))
            rows = cursor.fetchall()
            return [
                {
                    "id": row["id"],
                    "project_name": row["project_name"],
                    "module_name": row["module_name"],
                    "content_hash": row["content_hash"],
                    "content_json": row["content_json"],
                    "created_at": row["created_at"],
                }
                for row in rows
            ]
        finally:
            conn.close()

    def get_snapshot_history_by_id(
        self,
        snapshot_id: int,
        module_name: str,
        project_name: str | None = None,
    ) -> dict[str, Any] | None:
        """按主键读取单条快照历史（并校验项目与模块）。

        Args:
            snapshot_id: ``api_snapshot_history.id``。
            module_name: 模块名。
            project_name: 项目名；``None`` 时使用默认项目。

        Returns:
            dict[str, Any] | None: 与 :meth:`list_snapshot_history` 单项结构一致；不存在或范围不匹配时返回 ``None``。
        """
        target_project = project_name or self.default_project_name
        query = """
            SELECT id, project_name, module_name, content_hash, content_json, created_at
            FROM api_snapshot_history
            WHERE id = ? AND project_name = ? AND module_name = ?
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, (snapshot_id, target_project, module_name))
            row = cursor.fetchone()
            if not row:
                return None
            return {
                "id": row["id"],
                "project_name": row["project_name"],
                "module_name": row["module_name"],
                "content_hash": row["content_hash"],
                "content_json": row["content_json"],
                "created_at": row["created_at"],
            }
        finally:
            conn.close()

    # ========== 变更日志管理方法 ==========

    def save_change_log(
        self,
        module_name: str,
        diff_content: str,
        project_name: str | None = None,
        *,
        source: str = "auto_detection",
        compare_from_snapshot_id: int | None = None,
        compare_to_snapshot_id: int | None = None,
        change_report_json: str | None = None,
    ) -> int:
        """保存变更日志

        Args:
            module_name: 模块名
            diff_content: 变更报告内容（文本格式）
            project_name: 项目名，默认为配置中的 default 项目

        Returns:
            int: 新插入行的主键 ID。
        """
        target_project = project_name or self.default_project_name
        conn = sqlite3.connect(self.db_path)
        try:
            log_id = self.save_change_log_tx(
                conn,
                module_name,
                diff_content,
                target_project,
                source=source,
                compare_from_snapshot_id=compare_from_snapshot_id,
                compare_to_snapshot_id=compare_to_snapshot_id,
                change_report_json=change_report_json,
            )
            conn.commit()
            return log_id
        finally:
            conn.close()

    def get_change_logs_count(self, module_name: str, project_name: str | None = None) -> int:
        """获取模块的变更日志数量

        Args:
            module_name: 模块名
            project_name: 项目名，默认为配置中的 default 项目

        Returns:
            int: 变更日志数量
        """
        target_project = project_name or self.default_project_name
        query = "SELECT COUNT(*) FROM change_logs WHERE project_name = ? AND module_name = ?"
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (target_project, module_name))
            result = cursor.fetchone()
            return result[0] if result else 0
        finally:
            conn.close()

    def get_change_logs(
        self,
        module_name: str,
        limit: int | None = None,
        project_name: str | None = None,
    ) -> list[dict[str, Any]]:
        """获取模块的变更日志详情

        Args:
            module_name: 模块名
            limit: 返回的最大记录数，如果为 None 则返回所有记录
            project_name: 项目名，默认为配置中的 default 项目

        Returns:
            List[Dict[str, Any]]: 变更日志列表，每个元素包含 id, module_name, diff_content, created_at
        """
        target_project = project_name or self.default_project_name
        query = """
            SELECT id, project_name, module_name, source, compare_from_snapshot_id, compare_to_snapshot_id,
                   change_report_json, diff_content, created_at
            FROM change_logs
            WHERE project_name = ? AND module_name = ?
            ORDER BY created_at DESC
        """
        if limit:
            query += f" LIMIT {limit}"

        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, (target_project, module_name))
            rows = cursor.fetchall()
            return [
                {
                    "id": row["id"],
                    "project_name": row["project_name"],
                    "module_name": row["module_name"],
                    "source": row["source"],
                    "compare_from_snapshot_id": row["compare_from_snapshot_id"],
                    "compare_to_snapshot_id": row["compare_to_snapshot_id"],
                    "change_report_json": row["change_report_json"],
                    "diff_content": row["diff_content"],
                    "created_at": row["created_at"],
                }
                for row in rows
            ]
        finally:
            conn.close()

    # ========== 订阅者与订阅关系（subscribers / module_subscriptions）==========

    def get_subscribers_for_notification(
        self, module_name: str, project_name: str | None = None
    ) -> list[dict[str, Any]]:
        """查询某模块下需接收通知的订阅者（订阅者与订阅关系均活跃）。

        返回字段与历史 ``get_subscribers`` / ``module_subscribers`` 查询兼容。

        Args:
            module_name: 模块名。
            project_name: 项目名；默认使用配置中的 default 项目。

        Returns:
            每项含 ``subscriber_name``、``notification_type``、``notification_address``。
        """
        target_project = project_name or self.default_project_name
        query = """
            SELECT s.name AS subscriber_name, s.notification_type, s.notification_address
            FROM module_subscriptions ms
            INNER JOIN subscribers s ON s.id = ms.subscriber_id
            WHERE ms.project_name = ?
              AND ms.module_name = ?
              AND ms.is_active = 1
              AND s.is_active = 1
            ORDER BY s.name
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, (target_project, module_name))
            rows = cursor.fetchall()
            return [
                {
                    "subscriber_name": row["subscriber_name"],
                    "notification_type": row["notification_type"],
                    "notification_address": row["notification_address"],
                }
                for row in rows
            ]
        finally:
            conn.close()

    def get_subscribers(
        self, module_name: str, project_name: str | None = None
    ) -> list[dict[str, Any]]:
        """获取模块的活跃订阅者（委托 ``get_subscribers_for_notification``）。

        Args:
            module_name: 模块名。
            project_name: 项目名；默认使用配置中的 default 项目。

        Returns:
            与 ``get_subscribers_for_notification`` 相同结构的字典列表。
        """
        return self.get_subscribers_for_notification(module_name, project_name)

    def create_subscriber(
        self,
        name: str,
        notification_type: str,
        notification_address: str,
    ) -> int:
        """在 ``subscribers`` 表创建一条订阅者记录。

        Args:
            name: 显示名称。
            notification_type: ``email`` 或 ``feishu``。
            notification_address: 邮箱或飞书 Webhook URL。

        Returns:
            新记录主键 ``id``。

        Raises:
            ValueError: 通知类型非法。
            sqlite3.IntegrityError: ``(notification_type, notification_address)`` 已存在。
        """
        if notification_type not in ("email", "feishu"):
            raise ValueError(f"无效的通知类型: {notification_type}，应为 'email' 或 'feishu'")
        query = """
            INSERT INTO subscribers (name, notification_type, notification_address, is_active, updated_at)
            VALUES (?, ?, ?, 1, datetime('now'))
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (name, notification_type, notification_address))
            conn.commit()
            new_id = cursor.lastrowid
            if new_id is None:
                raise RuntimeError("INSERT succeeded but lastrowid is None")
            return int(new_id)
        finally:
            conn.close()

    def get_subscriber_by_id(self, subscriber_id: int) -> dict[str, Any] | None:
        """按主键读取订阅者。

        Args:
            subscriber_id: ``subscribers.id``。

        Returns:
            订阅者字段字典；不存在时为 ``None``。
        """
        query = """
            SELECT id, name, notification_type, notification_address, is_active, created_at, updated_at
            FROM subscribers
            WHERE id = ?
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, (subscriber_id,))
            row = cursor.fetchone()
            if row is None:
                return None
            return {
                "id": int(row["id"]),
                "name": row["name"],
                "notification_type": row["notification_type"],
                "notification_address": row["notification_address"],
                "is_active": bool(row["is_active"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
        finally:
            conn.close()

    def list_subscribers(self, include_inactive: bool = True) -> list[dict[str, Any]]:
        """列出全局订阅者并统计每人已订阅模块数。

        Args:
            include_inactive: 为 ``False`` 时仅返回档案 ``is_active=1`` 的订阅者。

        Returns:
            字典列表，含 ``id``、``name``、``notification_type``、``notification_address``、
            ``is_active``、``created_at``、``updated_at``、``subscription_count``。
        """
        where = "" if include_inactive else "WHERE s.is_active = 1"
        query = f"""
            SELECT s.id, s.name, s.notification_type, s.notification_address, s.is_active,
                   s.created_at, s.updated_at,
                   (SELECT COUNT(*) FROM module_subscriptions ms WHERE ms.subscriber_id = s.id) AS subscription_count
            FROM subscribers s
            {where}
            ORDER BY s.name
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query)
            rows = cursor.fetchall()
            return [
                {
                    "id": int(row["id"]),
                    "name": row["name"],
                    "notification_type": row["notification_type"],
                    "notification_address": row["notification_address"],
                    "is_active": bool(row["is_active"]),
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                    "subscription_count": int(row["subscription_count"]),
                }
                for row in rows
            ]
        finally:
            conn.close()

    def update_subscriber(
        self,
        subscriber_id: int,
        name: str,
        notification_type: str,
        notification_address: str,
        is_active: bool,
    ) -> int:
        """更新订阅者档案。

        Args:
            subscriber_id: 主键。
            name: 姓名。
            notification_type: ``email`` 或 ``feishu``。
            notification_address: 地址。
            is_active: 是否启用。

        Returns:
            受影响行数。

        Raises:
            ValueError: 通知类型非法。
            sqlite3.IntegrityError: 与其它行地址冲突。
        """
        if notification_type not in ("email", "feishu"):
            raise ValueError(f"无效的通知类型: {notification_type}，应为 'email' 或 'feishu'")
        query = """
            UPDATE subscribers
            SET name = ?, notification_type = ?, notification_address = ?, is_active = ?,
                updated_at = datetime('now')
            WHERE id = ?
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                query,
                (name, notification_type, notification_address, int(is_active), subscriber_id),
            )
            conn.commit()
            return cursor.rowcount
        finally:
            conn.close()

    def delete_subscriber(self, subscriber_id: int) -> int:
        """删除订阅者及其 ``module_subscriptions`` 行。

        Args:
            subscriber_id: ``subscribers.id``。

        Returns:
            ``subscribers`` 表删除行数（通常为 0 或 1）。
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM module_subscriptions WHERE subscriber_id = ?", (subscriber_id,))
            cursor.execute("DELETE FROM subscribers WHERE id = ?", (subscriber_id,))
            conn.commit()
            return cursor.rowcount
        finally:
            conn.close()

    def add_subscription(
        self,
        subscriber_id: int,
        project_name: str,
        module_name: str,
    ) -> int:
        """为订阅者新增一条模块订阅关系。

        Args:
            subscriber_id: ``subscribers.id``。
            project_name: 项目名。
            module_name: 模块名。

        Returns:
            新 ``module_subscriptions.id``。

        Raises:
            sqlite3.IntegrityError: 三元组已存在。
        """
        query = """
            INSERT INTO module_subscriptions (project_name, subscriber_id, module_name, is_active)
            VALUES (?, ?, ?, 1)
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(query, (project_name, subscriber_id, module_name))
            conn.commit()
            new_id = cursor.lastrowid
            if new_id is None:
                raise RuntimeError("INSERT succeeded but lastrowid is None")
            return int(new_id)
        finally:
            conn.close()

    def remove_subscription(self, subscription_id: int) -> int:
        """按关系主键删除一条订阅。

        Args:
            subscription_id: ``module_subscriptions.id``。

        Returns:
            删除行数。
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM module_subscriptions WHERE id = ?", (subscription_id,))
            conn.commit()
            return cursor.rowcount
        finally:
            conn.close()

    def set_subscription_active(self, subscription_id: int, is_active: bool) -> int:
        """启用或停用某条订阅关系。

        Args:
            subscription_id: ``module_subscriptions.id``。
            is_active: 目标状态。

        Returns:
            更新行数。
        """
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE module_subscriptions SET is_active = ? WHERE id = ?",
                (int(is_active), subscription_id),
            )
            conn.commit()
            return cursor.rowcount
        finally:
            conn.close()

    def list_subscriptions_by_module(
        self,
        module_name: str,
        project_name: str,
    ) -> list[dict[str, Any]]:
        """列出某项目下某模块的全部订阅关系（含订阅者信息）。

        Args:
            module_name: 模块名。
            project_name: 项目名。

        Returns:
            字典列表，键含 ``subscription_id``、``subscriber_id``、``subscriber_name``、
            ``notification_*``、``subscription_active``、``subscriber_active`` 等。
        """
        query = """
            SELECT ms.id AS subscription_id, ms.project_name, ms.module_name, ms.is_active AS subscription_active,
                   ms.created_at AS subscription_created_at,
                   s.id AS subscriber_id, s.name AS subscriber_name,
                   s.notification_type, s.notification_address, s.is_active AS subscriber_active
            FROM module_subscriptions ms
            INNER JOIN subscribers s ON s.id = ms.subscriber_id
            WHERE ms.project_name = ? AND ms.module_name = ?
            ORDER BY s.name
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, (project_name, module_name))
            rows = cursor.fetchall()
            return [
                {
                    "subscription_id": int(row["subscription_id"]),
                    "project_name": row["project_name"],
                    "module_name": row["module_name"],
                    "subscription_active": bool(row["subscription_active"]),
                    "subscription_created_at": row["subscription_created_at"],
                    "subscriber_id": int(row["subscriber_id"]),
                    "subscriber_name": row["subscriber_name"],
                    "notification_type": row["notification_type"],
                    "notification_address": row["notification_address"],
                    "subscriber_active": bool(row["subscriber_active"]),
                }
                for row in rows
            ]
        finally:
            conn.close()

    def list_subscriptions_by_subscriber(self, subscriber_id: int) -> list[dict[str, Any]]:
        """列出某订阅者的全部订阅关系。

        Args:
            subscriber_id: ``subscribers.id``。

        Returns:
            每项含 ``subscription_id``、``project_name``、``module_name``、``is_active``、``created_at``。
        """
        query = """
            SELECT id AS subscription_id, project_name, module_name, is_active, created_at
            FROM module_subscriptions
            WHERE subscriber_id = ?
            ORDER BY project_name, module_name
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, (subscriber_id,))
            rows = cursor.fetchall()
            return [
                {
                    "subscription_id": int(row["subscription_id"]),
                    "project_name": row["project_name"],
                    "module_name": row["module_name"],
                    "is_active": bool(row["is_active"]),
                    "created_at": row["created_at"],
                }
                for row in rows
            ]
        finally:
            conn.close()

    def list_subscriptions_by_project(self, project_name: str) -> list[dict[str, Any]]:
        """列出某项目下全部订阅关系行（跨模块，用于管理端汇总）。

        Args:
            project_name: 项目名。

        Returns:
            每项含 ``subscription_id``、``module_name``、``subscriber_*``、关系/档案启用标记等。
        """
        query = """
            SELECT ms.id AS subscription_id, ms.module_name, ms.is_active AS subscription_active,
                   s.id AS subscriber_id, s.name AS subscriber_name,
                   s.notification_type, s.notification_address, s.is_active AS subscriber_active
            FROM module_subscriptions ms
            INNER JOIN subscribers s ON s.id = ms.subscriber_id
            WHERE ms.project_name = ?
            ORDER BY ms.module_name, s.name
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, (project_name,))
            rows = cursor.fetchall()
            return [
                {
                    "subscription_id": int(row["subscription_id"]),
                    "module_name": row["module_name"],
                    "subscription_active": bool(row["subscription_active"]),
                    "subscriber_id": int(row["subscriber_id"]),
                    "subscriber_name": row["subscriber_name"],
                    "notification_type": row["notification_type"],
                    "notification_address": row["notification_address"],
                    "subscriber_active": bool(row["subscriber_active"]),
                }
                for row in rows
            ]
        finally:
            conn.close()

    def bulk_add_subscriptions(
        self,
        subscriber_id: int,
        targets: list[tuple[str, str]],
    ) -> tuple[int, int]:
        """批量添加 ``(project_name, module_name)`` 订阅；已存在则跳过。

        Args:
            subscriber_id: ``subscribers.id``。
            targets: ``(project_name, module_name)`` 列表。

        Returns:
            ``(成功插入数, 跳过数)``。
        """
        inserted = 0
        skipped = 0
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            for project_name, module_name in targets:
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO module_subscriptions (project_name, subscriber_id, module_name, is_active)
                    VALUES (?, ?, ?, 1)
                    """,
                    (project_name, subscriber_id, module_name),
                )
                if cursor.rowcount == 1:
                    inserted += 1
                else:
                    skipped += 1
            conn.commit()
            return (inserted, skipped)
        finally:
            conn.close()
