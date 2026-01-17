"""API 执行器接口定义"""
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from app.domain.models import ApiResult


class ApiExecutor(ABC):
    """API 执行器接口"""
    
    @abstractmethod
    async def execute(
        self,
        method: str,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
        body: Optional[Any] = None
    ) -> ApiResult:
        """
        执行 HTTP 请求
        
        Args:
            method: HTTP 方法（GET, POST, PUT, DELETE, PATCH 等）
            url: 完整的请求 URL
            headers: 请求头
            params: 查询参数
            body: 请求体
            
        Returns:
            ApiResult: API 调用结果
        """
        pass
