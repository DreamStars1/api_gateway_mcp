"""日志仓库端口。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

from app.domain.models.log_entry import LogCategory, LogEntry, LogStatus


class LogRepository(ABC):
    """日志仓储抽象接口。"""

    @abstractmethod
    def create_log(
        self,
        category: LogCategory,
        name: str,
        context: dict[str, Any] | None = None,
    ) -> int:
        """创建一条处于 ``started`` 状态的日志行。

        Args:
            category: 日志分类。
            name: 任务或操作名称。
            context: 可选 JSON 可序列化上下文。

        Returns:
            int: 新插入日志的主键 ID。
        """

    @abstractmethod
    def finish_log(
        self,
        log_id: int,
        status: LogStatus,
        summary: str | None = None,
        error_message: str | None = None,
    ) -> None:
        """将日志更新为终态并记录结束时间与摘要/错误。

        Args:
            log_id: :meth:`create_log` 返回的 ID。
            status: 终态（如成功、失败）。
            summary: 可选简短说明（如 HTTP 状态短语）。
            error_message: 失败时的错误信息。
        """

    @abstractmethod
    def query_logs(
        self,
        category: LogCategory | None = None,
        names: list[str] | None = None,
        statuses: list[LogStatus] | None = None,
        started_after: datetime | None = None,
        started_before: datetime | None = None,
        limit: int = 100,
    ) -> list[LogEntry]:
        """按条件查询日志列表。

        Args:
            category: 按分类过滤，``None`` 表示不限。
            names: 按任务名集合过滤，``None`` 表示不限。
            statuses: 按状态集合过滤，``None`` 表示不限。
            started_after: ``started_at`` 下界（含），``None`` 表示不限。
            started_before: ``started_at`` 上界（含），``None`` 表示不限。
            limit: 最大返回条数。

        Returns:
            list[LogEntry]: 匹配的日志实体列表，顺序由实现决定（通常按时间倒序）。
        """

    @abstractmethod
    def get_log_stats(
        self,
        category: LogCategory | None = None,
        names: list[str] | None = None,
        statuses: list[LogStatus] | None = None,
        started_after: datetime | None = None,
        started_before: datetime | None = None,
    ) -> dict[str, int]:
        """在相同过滤条件下返回聚合统计。

        Args:
            category: 按分类过滤，``None`` 表示不限。
            names: 按任务名集合过滤，``None`` 表示不限。
            statuses: 按状态集合过滤，``None`` 表示不限。
            started_after: ``started_at`` 下界（含），``None`` 表示不限。
            started_before: ``started_at`` 上界（含），``None`` 表示不限。

        Returns:
            dict[str, int]: 如 ``total``、各状态计数等，键名由实现约定。
        """

    @abstractmethod
    def delete_logs_before(self, cutoff: datetime) -> int:
        """删除 ``started_at`` 早于 ``cutoff`` 的日志。

        Args:
            cutoff: 截止时间（不含该时刻之后的记录；具体比较语义由实现定义）。

        Returns:
            int: 实际删除的行数。
        """
