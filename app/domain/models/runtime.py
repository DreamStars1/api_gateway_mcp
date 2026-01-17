"""运行时结果模型"""
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field


class ApiResult(BaseModel):
    """API 调用结果
    
    表示一次 API 调用的执行结果，包括响应状态、响应头、响应体等信息。
    用于 API 调用用例的返回结果。
    
    Attributes:
        status_code (int): HTTP 状态码，例如 200, 404, 500
        headers (Dict[str, str]): 响应头，key 为头名称，value 为头值
        body (Any): 响应体，可以是字典、列表或任何 JSON 可序列化的类型
        error (Optional[str]): 错误信息，如果调用失败则包含错误描述，成功时为 None
        execution_time_ms (float): 执行时间（毫秒），从发起请求到收到响应的时间
    
    Example:
        >>> result = ApiResult(
        ...     status_code=200,
        ...     headers={"Content-Type": "application/json"},
        ...     body={"id": 1, "name": "John"},
        ...     error=None,
        ...     execution_time_ms=123.45
        ... )
        
        >>> error_result = ApiResult(
        ...     status_code=404,
        ...     headers={},
        ...     body=None,
        ...     error="API not found: GET /api/users/999",
        ...     execution_time_ms=50.0
        ... )
    """
    status_code: int = Field(..., description="HTTP 状态码")
    headers: Dict[str, str] = Field(default_factory=dict, description="响应头")
    body: Any = Field(None, description="响应体")
    error: Optional[str] = Field(None, description="错误信息")
    execution_time_ms: float = Field(..., description="执行时间（毫秒）")
