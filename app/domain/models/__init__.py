"""领域模型模块

本模块包含所有领域模型，按功能分为：
- catalog: 目录相关模型（Level 1 & 2）
- definition: API 定义相关模型（Level 3）
- runtime: 运行时结果模型

所有模型都使用 Pydantic BaseModel，支持类型验证和序列化。
"""

from .catalog import ApiCatalog, ApiList, Category
from .definition import ApiDefinition, ApiSummary, Parameter
from .log_entry import LogCategory, LogEntry, LogStatus
from .module import Module
from .notification_payload import NotificationHighlight, NotificationPayload, NotificationStats
from .runtime import ApiResult

__all__ = [
    "Category",
    "ApiCatalog",
    "ApiList",
    "ApiSummary",
    "Parameter",
    "ApiDefinition",
    "ApiResult",
    "Module",
    "LogCategory",
    "LogStatus",
    "LogEntry",
    "NotificationPayload",
    "NotificationStats",
    "NotificationHighlight",
]
