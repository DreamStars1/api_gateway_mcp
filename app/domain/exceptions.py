"""领域层异常定义"""
from typing import Optional


class DomainError(Exception):
    """领域层基础异常
    
    所有领域层异常的基类，用于区分领域异常和系统异常。
    所有自定义的领域异常都应该继承此类。
    
    Attributes:
        message (str): 错误消息
    """


class ApiNotFoundError(DomainError):
    """当查询的 API 不存在时抛出
    
    当通过 path 和 method 查询 API 定义时，如果找不到对应的 API，
    则抛出此异常。
    
    Attributes:
        path (str): 请求的 API 路径
        method (str): 请求的 HTTP 方法
        message (str): 格式化的错误消息，格式为 "API not found: {method} {path}"
    
    Args:
        path: API 路径，例如 "/api/users/{id}"
        method: HTTP 方法，例如 "GET", "POST" 等
    
    Raises:
        ApiNotFoundError: 当指定的 API 不存在时
    """
    
    def __init__(self, path: str, method: str):
        """
        Args:
            path: API 路径
            method: HTTP 方法
        """
        self.path = path
        self.method = method
        self.message = f"API not found: {method} {path}"
        super().__init__(self.message)


class DocumentParseError(DomainError):
    """Swagger 文档解析失败时抛出
    
    当尝试解析 Swagger/OpenAPI 文档时，如果文档格式错误、
    缺少必需字段或无法解析，则抛出此异常。
    
    Attributes:
        message (str): 错误消息，描述解析失败的原因
        cause (Optional[Exception]): 原始异常（如果有）
    
    Args:
        message: 错误消息，描述解析失败的原因
        cause: 可选的原始异常，用于异常链追踪
    
    Raises:
        DocumentParseError: 当 Swagger 文档解析失败时
    """
    
    def __init__(self, message: str, cause: Optional[Exception] = None):
        """
        Args:
            message: 错误消息
            cause: 可选的原始异常
        """
        self.message = message
        self.cause = cause
        super().__init__(self.message)


class ApiModuleNotFoundError(DomainError):
    """当查询的模块不存在时抛出
    
    注意：与内置的 ModuleNotFoundError 同名但用途不同。
    内置异常用于 Python 模块导入失败，此异常用于 API 模块（分类）不存在。
    
    当通过模块名查询 API 列表时，如果该模块不存在，则抛出此异常。
    
    Attributes:
        module (str): 请求的模块名
        message (str): 格式化的错误消息，格式为 "API module not found: {module}"
    
    Args:
        module: 模块名（分类名），例如 "User", "Order" 等
    
    Raises:
        ApiModuleNotFoundError: 当指定的模块不存在时
    """
    
    def __init__(self, module: str):
        """
        Args:
            module: 模块名
        """
        self.module = module
        self.message = f"API module not found: {module}"
        super().__init__(self.message)


class InvalidApiDefinitionError(DomainError):
    """API 定义无效时抛出
    
    当 API 定义缺少必需字段、字段格式错误或不符合规范时，
    则抛出此异常。
    
    Attributes:
        message (str): 错误消息，描述定义无效的原因
        path (Optional[str]): 相关的 API 路径（如果有）
        method (Optional[str]): 相关的 HTTP 方法（如果有）
    
    Args:
        message: 错误消息，描述定义无效的原因
        path: 可选的 API 路径
        method: 可选的 HTTP 方法
    
    Raises:
        InvalidApiDefinitionError: 当 API 定义无效时
    """
    
    def __init__(self, message: str, path: Optional[str] = None, method: Optional[str] = None):
        """
        Args:
            message: 错误消息
            path: 可选的 API 路径
            method: 可选的 HTTP 方法
        """
        self.message = message
        self.path = path
        self.method = method
        super().__init__(self.message)
