"""API 定义相关模型（Level 3）"""
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class ApiSummary(BaseModel):
    """API 摘要信息
    
    包含 API 的基本信息，用于 Level 2 查询返回。
    不包含详细的参数和响应定义，只包含基本信息。
    
    Attributes:
        id (str): operationId，API 的唯一标识符
        path (str): API 路径，例如 "/api/users/{id}"
        method (str): HTTP 方法，例如 "GET", "POST", "PUT", "DELETE"
        summary (str): API 摘要，简短的描述信息
    
    Example:
        >>> api = ApiSummary(
        ...     id="getUserById",
        ...     path="/api/users/{id}",
        ...     method="GET",
        ...     summary="根据ID获取用户信息"
        ... )
    """
    id: str = Field(..., description="operationId")
    path: str = Field(..., description="API 路径")
    method: str = Field(..., description="HTTP 方法")
    summary: str = Field(..., description="API 摘要")


class Parameter(BaseModel):
    """API 参数定义
    
    定义 API 的一个参数，包括路径参数、查询参数、请求头参数等。
    
    Attributes:
        name (str): 参数名
        in_ (str): 参数位置，可能的值：
            - "path": 路径参数，例如 "/api/users/{id}" 中的 id
            - "query": 查询参数，例如 "?page=1&size=10"
            - "header": 请求头参数
            - "cookie": Cookie 参数
        required (bool): 是否必填，默认为 False
        schema_ (Optional[Dict[str, Any]]): 参数的 JSON Schema 定义，包含类型、格式等
        description (Optional[str]): 参数的详细描述
    
    Example:
        >>> param = Parameter(
        ...     name="id",
        ...     in_="path",
        ...     required=True,
        ...     schema_={"type": "integer", "format": "int64"},
        ...     description="用户ID"
        ... )
    """
    name: str = Field(..., description="参数名")
    in_: str = Field(..., alias="in", description="参数位置（path/query/header）")
    required: bool = Field(default=False, description="是否必填")
    schema_: Optional[Dict[str, Any]] = Field(None, alias="schema", description="参数 schema")
    description: Optional[str] = Field(None, description="参数描述")


class ApiDefinition(BaseModel):
    """API 完整定义（Level 3 返回）
    
    包含 API 的完整信息，包括所有参数、请求体、响应等详细定义。
    这是三级查询的第三级，返回完整的 JSON Schema 参数定义。
    
    Attributes:
        operation_id (str): 操作 ID，API 的唯一标识符，例如 "getUserById"
        path (str): API 路径，例如 "/api/users/{id}"
        method (str): HTTP 方法，例如 "GET", "POST", "PUT", "DELETE", "PATCH"
        summary (str): API 摘要，简短的描述信息
        description (Optional[str]): API 详细描述，包含更多信息
        parameters (List[Parameter]): 参数列表，包括路径参数、查询参数等
        request_body_schema (Optional[Dict[str, Any]]): 请求体 schema，JSON Schema 格式
        responses (Dict[str, Any]): 响应定义，key 为 HTTP 状态码（字符串），value 为响应 schema
    
    Example:
        >>> api_def = ApiDefinition(
        ...     operation_id="getUserById",
        ...     path="/api/users/{id}",
        ...     method="GET",
        ...     summary="根据ID获取用户信息",
        ...     description="根据用户ID获取用户的详细信息",
        ...     parameters=[
        ...         Parameter(name="id", in_="path", required=True, ...)
        ...     ],
        ...     request_body_schema=None,
        ...     responses={"200": {...}, "404": {...}}
        ... )
    """
    operation_id: str = Field(..., description="操作 ID")
    path: str = Field(..., description="API 路径")
    method: str = Field(..., description="HTTP 方法")
    summary: str = Field(..., description="API 摘要")
    description: Optional[str] = Field(None, description="API 描述")
    parameters: List[Parameter] = Field(default_factory=list, description="参数列表")
    request_body_schema: Optional[Dict[str, Any]] = Field(None, description="请求体 schema")
    responses: Dict[str, Any] = Field(default_factory=dict, description="响应定义")
