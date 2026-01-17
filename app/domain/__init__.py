"""领域层模块"""
# 导出模型
from .models import (
    Category,
    ApiCatalog,
    ApiList,
    ApiSummary,
    Parameter,
    ApiDefinition,
    ApiResult,
)

# 导出端口接口
from .ports.api_repository import ApiRepository
from .ports.api_executor import ApiExecutor

# 导出异常
from .exceptions import (
    DomainError,
    ApiNotFoundError,
    DocumentParseError,
    ModuleNotFoundError as ApiModuleNotFoundError,  # 避免与内置异常冲突
    InvalidApiDefinitionError,
)

__all__ = [
    # 模型
    "Category",
    "ApiCatalog",
    "ApiList",
    "ApiSummary",
    "Parameter",
    "ApiDefinition",
    "ApiResult",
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
