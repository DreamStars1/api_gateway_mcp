"""API 目录相关模型（Level 1 & 2）"""
from typing import List
from pydantic import BaseModel, Field
from .definition import ApiSummary


class Category(BaseModel):
    """API 分类
    
    表示一个 API 分类（模块），包含该分类下的所有 API 列表。
    用于 Level 1 和 Level 2 查询的返回结果。
    
    Attributes:
        name (str): 分类名称（模块名），例如 "User", "Order", "Payment"
        apis (List[ApiSummary]): 该分类下的 API 列表，每个 API 包含基本信息
    """
    name: str = Field(..., description="分类名称（模块名）")
    apis: List[ApiSummary] = Field(..., description="该分类下的 API 列表")


class ApiCatalog(BaseModel):
    """API 目录（Level 1 返回）
    
    包含所有 API 分类的完整目录结构。
    这是三级查询的第一级，只返回模块名列表，避免 Token 爆炸。
    
    Attributes:
        categories (List[Category]): 分类列表，每个分类包含模块名和该模块下的 API 列表
    
    Example:
        >>> catalog = ApiCatalog(categories=[
        ...     Category(name="User", apis=[...]),
        ...     Category(name="Order", apis=[...])
        ... ])
    """
    categories: List[Category] = Field(..., description="分类列表")


class ApiList(BaseModel):
    """API 列表（Level 2 返回）
    
    包含指定模块下的所有 API 列表。
    这是三级查询的第二级，返回模块下的 API 基本信息（path, method, summary）。
    
    Attributes:
        module (str): 模块名（分类名），例如 "User"
        apis (List[ApiSummary]): API 列表，每个 API 包含 path, method, summary 等信息
    
    Example:
        >>> api_list = ApiList(
        ...     module="User",
        ...     apis=[
        ...         ApiSummary(id="getUser", path="/api/users/{id}", method="GET", summary="获取用户"),
        ...         ApiSummary(id="createUser", path="/api/users", method="POST", summary="创建用户")
        ...     ]
        ... )
    """
    module: str = Field(..., description="模块名")
    apis: List[ApiSummary] = Field(..., description="API 列表")
