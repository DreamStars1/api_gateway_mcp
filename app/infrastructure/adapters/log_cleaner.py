"""日志自动清理组件。"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from app.domain.ports.log_repository import LogRepository

logger = logging.getLogger(__name__)


class LogCleaner:
    """按保留期删除过期日志。"""

    def __init__(self, log_repo: LogRepository, retention_days: int = 7) -> None:
        """初始化清理器。

        Args:
            log_repo: 日志仓储，用于按时间删除。
            retention_days: 保留最近若干天的日志，更早的删除。
        """
        self.log_repo = log_repo
        self.retention_days = retention_days

    def clean_logs(self) -> int:
        """按保留策略删除过期日志。

        Returns:
            int: 实际删除的条数；发生异常时返回 ``0`` 并记录错误日志。
        """
        try:
            cutoff = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=self.retention_days)
            deleted = self.log_repo.delete_logs_before(cutoff)
            logger.info("日志清理完成，删除 %d 条记录（保留 %d 天）", deleted, self.retention_days)
            return deleted
        except Exception:
            logger.error("日志清理失败", exc_info=True)
            return 0
