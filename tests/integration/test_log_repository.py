"""日志仓储集成测试。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.domain.models.log_entry import LogCategory, LogStatus
from app.infrastructure.adapters.log_repo import SQLiteLogRepository


def test_log_roundtrip_and_stats(tmp_path) -> None:
    """验证 create/finish/query/stats 主路径。"""
    db_path = tmp_path / "logs.db"
    repo = SQLiteLogRepository(str(db_path))

    log_id = repo.create_log(
        category=LogCategory.SCHEDULED_TASK,
        name="service_discovery",
        context={"project_name": "demo"},
    )
    repo.finish_log(log_id, LogStatus.SUCCESS, summary="ok")

    logs = repo.query_logs(limit=10)
    assert len(logs) == 1
    assert logs[0].id == log_id
    assert logs[0].status == LogStatus.SUCCESS
    assert logs[0].context == {"project_name": "demo"}

    stats = repo.get_log_stats()
    assert stats["total"] == 1
    assert stats["success_count"] == 1
    assert stats["failed_count"] == 0
    assert stats["started_count"] == 0


def test_query_limit_clamped_to_1000(tmp_path) -> None:
    """验证 query 上限截断。"""
    db_path = tmp_path / "logs_limit.db"
    repo = SQLiteLogRepository(str(db_path))
    for i in range(1200):
        repo.create_log(LogCategory.HTTP_REQUEST, f"req_{i}")
    logs = repo.query_logs(limit=5000)
    assert len(logs) == 1000


def test_delete_logs_before(tmp_path) -> None:
    """验证清理删除行为。"""
    db_path = tmp_path / "logs_clean.db"
    repo = SQLiteLogRepository(str(db_path))
    old_id = repo.create_log(LogCategory.SCHEDULED_TASK, "old")
    new_id = repo.create_log(LogCategory.SCHEDULED_TASK, "new")
    repo.finish_log(old_id, LogStatus.SUCCESS)
    repo.finish_log(new_id, LogStatus.SUCCESS)

    cutoff = datetime.now(UTC).replace(tzinfo=None) + timedelta(seconds=1)
    deleted = repo.delete_logs_before(cutoff)
    assert deleted >= 2
