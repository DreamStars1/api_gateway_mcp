"""日志管理用例。"""

from __future__ import annotations

from datetime import datetime

from app.domain.models.log_entry import LogCategory, LogEntry, LogStatus
from app.domain.ports.log_repository import LogRepository


class QueryLogsUseCase:
    """按条件分页查询任务日志列表。"""

    def __init__(self, log_repo: LogRepository) -> None:
        """初始化用例。

        Args:
            log_repo: 日志仓储端口实现。
        """
        self._log_repo = log_repo

    def execute(
        self,
        category: LogCategory | None = None,
        names: list[str] | None = None,
        statuses: list[LogStatus] | None = None,
        started_after: datetime | None = None,
        started_before: datetime | None = None,
        limit: int = 100,
    ) -> list[LogEntry]:
        """查询日志条目。

        Args:
            category: 按分类过滤，``None`` 表示不限。
            names: 按任务名白名单过滤，``None`` 表示不限。
            statuses: 按状态过滤，``None`` 表示不限。
            started_after: 起始时间下界（含），``None`` 表示不限。
            started_before: 起始时间上界（含），``None`` 表示不限。
            limit: 最大返回条数，上限由仓储实现约束。

        Returns:
            list[LogEntry]: 按 ``started_at`` 倒序的日志列表。
        """
        return self._log_repo.query_logs(
            category=category,
            names=names,
            statuses=statuses,
            started_after=started_after,
            started_before=started_before,
            limit=limit,
        )


class GetLogStatsUseCase:
    """按条件聚合任务日志状态计数。"""

    def __init__(self, log_repo: LogRepository) -> None:
        """初始化用例。

        Args:
            log_repo: 日志仓储端口实现。
        """
        self._log_repo = log_repo

    def execute(
        self,
        category: LogCategory | None = None,
        names: list[str] | None = None,
        statuses: list[LogStatus] | None = None,
        started_after: datetime | None = None,
        started_before: datetime | None = None,
    ) -> dict[str, int]:
        """返回与查询条件匹配的统计信息。

        Args:
            category: 按分类过滤，``None`` 表示不限。
            names: 按任务名白名单过滤，``None`` 表示不限。
            statuses: 按状态过滤，``None`` 表示不限。
            started_after: 起始时间下界（含），``None`` 表示不限。
            started_before: 起始时间上界（含），``None`` 表示不限。

        Returns:
            dict[str, int]: 通常包含 ``total``、``success_count``、``failed_count``、``started_count`` 等键。
        """
        return self._log_repo.get_log_stats(
            category=category,
            names=names,
            statuses=statuses,
            started_after=started_after,
            started_before=started_before,
        )
