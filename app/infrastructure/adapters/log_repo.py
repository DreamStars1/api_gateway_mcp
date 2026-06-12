"""SQLite 日志仓储实现。"""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import UTC, datetime
from typing import Any

from app.domain.models.log_entry import LogCategory, LogEntry, LogStatus
from app.domain.ports.log_repository import LogRepository

logger = logging.getLogger(__name__)


class SQLiteLogRepository(LogRepository):
    """日志仓储 SQLite 适配器。"""

    def __init__(self, db_path: str) -> None:
        """打开数据库并确保 ``task_logs`` 表及索引存在。

        Args:
            db_path: SQLite 数据库文件路径。
        """
        self.db_path = db_path
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            self._ensure_table(cursor)
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _ensure_table(cursor: sqlite3.Cursor) -> None:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS task_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                name TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'started',
                started_at DATETIME NOT NULL,
                finished_at DATETIME,
                summary TEXT,
                error_message TEXT,
                context TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_task_logs_started_at
            ON task_logs (started_at)
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_task_logs_category_name
            ON task_logs (category, name)
            """
        )

    @staticmethod
    def _dt_to_sql(value: datetime) -> str:
        return value.strftime("%Y-%m-%d %H:%M:%S")

    @staticmethod
    def _parse_datetime(value: str | None) -> datetime | None:
        if not value:
            return None
        try:
            return datetime.strptime(str(value), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None

    def create_log(
        self,
        category: LogCategory,
        name: str,
        context: dict[str, Any] | None = None,
    ) -> int:
        """插入一条 ``started`` 状态日志并返回新行 ID。

        Args:
            category: 日志分类枚举值。
            name: 任务名。
            context: 可选 JSON 可序列化字典，存为 ``TEXT``。

        Returns:
            int: 新日志主键。
        """
        now = self._dt_to_sql(datetime.now(UTC).replace(tzinfo=None))
        context_text: str | None
        try:
            context_text = json.dumps(context, ensure_ascii=False) if context is not None else None
        except (TypeError, ValueError):
            context_text = None
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO task_logs (category, name, status, started_at, context)
                VALUES (?, ?, ?, ?, ?)
                """,
                (category.value, name, LogStatus.STARTED.value, now, context_text),
            )
            conn.commit()
            return int(cursor.lastrowid)
        finally:
            conn.close()

    def finish_log(
        self,
        log_id: int,
        status: LogStatus,
        summary: str | None = None,
        error_message: str | None = None,
    ) -> None:
        """更新指定 ID 的日志为终态。

        Args:
            log_id: 日志主键。
            status: 终态。
            summary: 可选成功摘要。
            error_message: 可选失败信息。
        """
        finished_at = self._dt_to_sql(datetime.now(UTC).replace(tzinfo=None))
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE task_logs
                SET status = ?, finished_at = ?, summary = ?, error_message = ?
                WHERE id = ?
                """,
                (status.value, finished_at, summary, error_message, log_id),
            )
            conn.commit()
            if cursor.rowcount == 0:
                logger.warning("finish_log called with missing log_id=%s", log_id)
        finally:
            conn.close()

    def query_logs(
        self,
        category: LogCategory | None = None,
        names: list[str] | None = None,
        statuses: list[LogStatus] | None = None,
        started_after: datetime | None = None,
        started_before: datetime | None = None,
        limit: int = 100,
    ) -> list[LogEntry]:
        """按条件查询 ``task_logs`` 并映射为 :class:`~app.domain.models.log_entry.LogEntry`。

        Args:
            category: 分类过滤。
            names: 任务名 IN 列表。
            statuses: 状态 IN 列表。
            started_after: ``started_at`` 下界。
            started_before: ``started_at`` 上界。
            limit: 最大条数（实现侧限制在 1–1000）。

        Returns:
            list[LogEntry]: 按 ``started_at`` 倒序。
        """
        safe_limit = max(1, min(int(limit), 1000))
        clauses: list[str] = []
        params: list[Any] = []

        if category is not None:
            clauses.append("category = ?")
            params.append(category.value)
        if names:
            placeholders = ",".join("?" for _ in names)
            clauses.append(f"name IN ({placeholders})")
            params.extend(names)
        if statuses:
            placeholders = ",".join("?" for _ in statuses)
            clauses.append(f"status IN ({placeholders})")
            params.extend([s.value for s in statuses])
        if started_after is not None:
            clauses.append("started_at >= ?")
            params.append(self._dt_to_sql(started_after))
        if started_before is not None:
            clauses.append("started_at <= ?")
            params.append(self._dt_to_sql(started_before))

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = f"""
            SELECT id, category, name, status, started_at, finished_at, summary, error_message, context, created_at
            FROM task_logs
            {where_sql}
            ORDER BY started_at DESC
            LIMIT ?
        """
        params.append(safe_limit)

        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, tuple(params))
            rows = cursor.fetchall()
            out: list[LogEntry] = []
            for row in rows:
                try:
                    context = json.loads(row["context"]) if row["context"] else None
                except json.JSONDecodeError:
                    context = None
                out.append(
                    LogEntry(
                        id=int(row["id"]),
                        category=LogCategory(row["category"]),
                        name=str(row["name"]),
                        status=LogStatus(row["status"]),
                        started_at=self._parse_datetime(row["started_at"])
                        or datetime.now(UTC).replace(tzinfo=None),
                        finished_at=self._parse_datetime(row["finished_at"]),
                        summary=row["summary"],
                        error_message=row["error_message"],
                        context=context,
                        created_at=self._parse_datetime(row["created_at"]),
                    )
                )
            return out
        finally:
            conn.close()

    def get_log_stats(
        self,
        category: LogCategory | None = None,
        names: list[str] | None = None,
        statuses: list[LogStatus] | None = None,
        started_after: datetime | None = None,
        started_before: datetime | None = None,
    ) -> dict[str, int]:
        """返回与 :meth:`query_logs` 相同过滤条件下的聚合统计。

        Args:
            category: 分类过滤。
            names: 任务名 IN 列表。
            statuses: 状态 IN 列表。
            started_after: ``started_at`` 下界。
            started_before: ``started_at`` 上界。

        Returns:
            dict[str, int]: 包含 ``total``、``success_count``、``failed_count``、``started_count``。
        """
        clauses: list[str] = []
        params: list[Any] = []

        if category is not None:
            clauses.append("category = ?")
            params.append(category.value)
        if names:
            placeholders = ",".join("?" for _ in names)
            clauses.append(f"name IN ({placeholders})")
            params.extend(names)
        if statuses:
            placeholders = ",".join("?" for _ in statuses)
            clauses.append(f"status IN ({placeholders})")
            params.extend([s.value for s in statuses])
        if started_after is not None:
            clauses.append("started_at >= ?")
            params.append(self._dt_to_sql(started_after))
        if started_before is not None:
            clauses.append("started_at <= ?")
            params.append(self._dt_to_sql(started_before))

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        query = f"""
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) AS success_count,
                SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS failed_count,
                SUM(CASE WHEN status = 'started' THEN 1 ELSE 0 END) AS started_count
            FROM task_logs
            {where_sql}
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            cursor = conn.cursor()
            cursor.execute(query, tuple(params))
            row = cursor.fetchone()
            if row is None:
                return {"total": 0, "success_count": 0, "failed_count": 0, "started_count": 0}
            return {
                "total": int(row["total"] or 0),
                "success_count": int(row["success_count"] or 0),
                "failed_count": int(row["failed_count"] or 0),
                "started_count": int(row["started_count"] or 0),
            }
        finally:
            conn.close()

    def delete_logs_before(self, cutoff: datetime) -> int:
        """删除 ``started_at`` 早于 ``cutoff`` 的日志行。

        Args:
            cutoff: 截止时间（naive，与存储一致）。

        Returns:
            int: ``sqlite3`` 报告删除行数。
        """
        cutoff_text = self._dt_to_sql(cutoff)
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM task_logs WHERE started_at < ?", (cutoff_text,))
            conn.commit()
            return int(cursor.rowcount)
        finally:
            conn.close()
