"""通知负载领域模型。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class NotificationStats(BaseModel):
    """通知统计摘要。"""

    added: int = Field(default=0)
    removed: int = Field(default=0)
    modified: int = Field(default=0)
    other: int = Field(default=0)
    total: int = Field(default=0)


class NotificationHighlight(BaseModel):
    """通知重点变更行。"""

    change_type: str = Field(..., description="added/removed/modified/other")
    method: str = Field(default="", description="HTTP method")
    path: str = Field(default="", description="API path")
    summary: str = Field(default="", description="Human-readable summary")


class NotificationPayload(BaseModel):
    """统一通知负载。

    Attributes:
        project_name: 项目名。
        module_name: 模块名。
        change_log_id: 变更日志 ID。
        source: 变更来源（auto_detection/manual_snapshot_compare）。
        created_at: 生成时间字符串。
        stats: 统计摘要。
        highlights: 重点接口变更（默认最多 20 条）。
        priority_hint: 机器优先级提示。
        detail_url: 管理页详情链接（可为空）。
        detail_quality: 明细完整性（complete/partial/missing/legacy_incomplete）。
    """

    project_name: str = Field(...)
    module_name: str = Field(...)
    change_log_id: int = Field(...)
    source: str = Field(default="auto_detection")
    created_at: str = Field(default="")
    stats: NotificationStats = Field(default_factory=NotificationStats)
    highlights: list[NotificationHighlight] = Field(default_factory=list)
    priority_hint: str = Field(default="")
    detail_url: str = Field(default="")
    detail_quality: str = Field(default="complete")
