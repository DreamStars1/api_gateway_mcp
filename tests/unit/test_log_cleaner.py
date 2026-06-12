"""日志清理器单元测试。"""

from __future__ import annotations

from datetime import datetime

from app.infrastructure.adapters.log_cleaner import LogCleaner


class _FakeLogRepo:
    def __init__(self, should_fail: bool = False) -> None:
        self.should_fail = should_fail
        self.cutoff: datetime | None = None

    def delete_logs_before(self, cutoff: datetime) -> int:
        if self.should_fail:
            raise RuntimeError("boom")
        self.cutoff = cutoff
        return 3


def test_clean_logs_success() -> None:
    """成功路径返回删除数量。"""
    repo = _FakeLogRepo()
    cleaner = LogCleaner(repo, retention_days=7)
    deleted = cleaner.clean_logs()
    assert deleted == 3
    assert repo.cutoff is not None


def test_clean_logs_exception_returns_zero() -> None:
    """异常路径不抛错且返回 0。"""
    repo = _FakeLogRepo(should_fail=True)
    cleaner = LogCleaner(repo, retention_days=7)
    assert cleaner.clean_logs() == 0
