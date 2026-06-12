"""领域层模块"""

# 导出模型
# 导出异常
from .exceptions import (
    ApiModuleNotFoundError,
    ApiNotFoundError,
    DocumentParseError,
    DomainError,
    InvalidApiDefinitionError,
)
from .models import (
    ApiCatalog,
    ApiDefinition,
    ApiList,
    ApiResult,
    ApiSummary,
    Category,
    LogCategory,
    LogEntry,
    LogStatus,
    Parameter,
)
from .ports.api_executor import ApiExecutor

# 导出端口接口
from .ports.api_repository import ApiRepository

__all__ = [
    # 模型
    "Category",
    "ApiCatalog",
    "ApiList",
    "ApiSummary",
    "Parameter",
    "ApiDefinition",
    "ApiResult",
    "LogCategory",
    "LogStatus",
    "LogEntry",
    # 端口接口
    "ApiRepository",
    "ApiExecutor",
    # 异常
    "DomainError",
    "ApiNotFoundError",
    "DocumentParseError",
    "ApiModuleNotFoundError",  # 重命名以避免与内置异常冲突
    "InvalidApiDefinitionError",
]
