"""日志领域模型。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any


class LogCategory(str, Enum):
    """日志分类。"""

    SCHEDULED_TASK = "scheduled_task"
    HTTP_REQUEST = "http_request"


class LogStatus(str, Enum):
    """日志状态。"""

    STARTED = "started"
    SUCCESS = "success"
    FAILED = "failed"


@dataclass(slots=True)
class LogEntry:
    """结构化日志条目。"""

    id: int
    category: LogCategory
    name: str
    status: LogStatus
    started_at: datetime
    finished_at: datetime | None = None
    summary: str | None = None
    error_message: str | None = None
    context: dict[str, Any] | None = None
    created_at: datetime | None = None
