"""项目维度仓储集成测试。"""

import gc
import os
import sqlite3
import tempfile

from app.infrastructure.adapters.database_repo import DatabaseRepository


def _create_temp_db_path() -> str:
    """创建临时数据库路径。"""
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    return db_path


def test_default_project_exists_after_init():
    """初始化后应存在 default 项目。"""
    db_path = _create_temp_db_path()
    try:
        db_repo = DatabaseRepository(db_path=db_path)
        projects = db_repo.list_projects(include_inactive=True)
        names = {p["name"] for p in projects}
        assert "default" in names
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)


def test_modules_are_isolated_by_project():
    """同名模块应可在不同项目并存且查询隔离。"""
    db_path = _create_temp_db_path()
    try:
        db_repo = DatabaseRepository(db_path=db_path)
        db_repo.upsert_project(name="java-core", doc_source_type="swagger_resources")
        db_repo.upsert_project(name="py-account", doc_source_type="openapi_json")

        db_repo.insert_module(name="User", manual_control=True, project_name="java-core")
        db_repo.insert_module(name="User", manual_control=True, project_name="py-account")

        java_modules = db_repo.get_modules(include_inactive=True, project_name="java-core")
        py_modules = db_repo.get_modules(include_inactive=True, project_name="py-account")

        assert len(java_modules) == 1
        assert len(py_modules) == 1
        assert java_modules[0].name == "User"
        assert py_modules[0].name == "User"
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)


def test_remove_subscription_by_project_isolation():
    """移除某项目下的订阅关系不应影响同一订阅者在其它项目下的订阅。"""
    db_path = _create_temp_db_path()
    try:
        db_repo = DatabaseRepository(db_path=db_path)
        db_repo.upsert_project(name="java-core", doc_source_type="swagger_resources")
        db_repo.upsert_project(name="py-account", doc_source_type="openapi_json")

        db_repo.insert_module(name="User", project_name="java-core")
        db_repo.insert_module(name="User", project_name="py-account")

        sid = db_repo.create_subscriber(
            "Alice",
            "email",
            "alice@example.com",
        )
        db_repo.add_subscription(sid, "java-core", "User")
        db_repo.add_subscription(sid, "py-account", "User")

        java_rows = db_repo.list_subscriptions_by_module("User", "java-core")
        assert len(java_rows) == 1
        db_repo.remove_subscription(java_rows[0]["subscription_id"])

        java_subscribers = db_repo.list_subscriptions_by_module("User", "java-core")
        py_subscribers = db_repo.list_subscriptions_by_module("User", "py-account")
        assert len(java_subscribers) == 0
        assert len(py_subscribers) == 1
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)


def test_api_snapshots_old_module_unique_migrates_to_composite():
    """旧库仅有 UNIQUE(module_name) 时应迁移为 (project_name, module_name)，避免多项目争用一行。"""
    db_path = _create_temp_db_path()
    try:
        raw = sqlite3.connect(db_path)
        raw.execute(
            """
            CREATE TABLE api_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                module_name TEXT NOT NULL UNIQUE,
                content_json TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                project_name TEXT NOT NULL DEFAULT 'default'
            )
            """
        )
        raw.commit()
        raw.close()

        DatabaseRepository(db_path=db_path)

        raw = sqlite3.connect(db_path)
        cur = raw.cursor()
        ddl_row = cur.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'api_snapshots'"
        ).fetchone()
        assert ddl_row is not None
        assert "unique(project_name, module_name)" in ddl_row[0].lower()
        unique_index_cols: list[str] = []
        for row in cur.execute("PRAGMA index_list('api_snapshots')"):
            if row[2] != 0:
                idx_name = row[1]
                unique_index_cols = [r[2] for r in cur.execute(f"PRAGMA index_info('{idx_name}')")]
                break
        assert set(unique_index_cols) == {"project_name", "module_name"}
        raw.close()

        db_repo = DatabaseRepository(db_path=db_path)
        db_repo.upsert_project(name="proj-a", doc_source_type="openapi_json")
        db_repo.upsert_project(name="proj-b", doc_source_type="openapi_json")
        with db_repo.immediate_transaction() as conn:
            db_repo.save_snapshot_tx(conn, "default", '{"a":1}', "ha", project_name="proj-a")
        with db_repo.immediate_transaction() as conn:
            db_repo.save_snapshot_tx(conn, "default", '{"b":2}', "hb", project_name="proj-b")
        check = sqlite3.connect(db_path)
        try:
            n = check.execute(
                "SELECT COUNT(*) FROM api_snapshots WHERE module_name = 'default'"
            ).fetchone()[0]
            assert n == 2
        finally:
            check.close()
        del db_repo
        gc.collect()
    finally:
        if os.path.exists(db_path):
            os.remove(db_path)
