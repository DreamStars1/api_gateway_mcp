"""API 仓库接口定义"""
from abc import ABC, abstractmethod
from typing import List, Optional
from app.domain.models import ApiCatalog, ApiList, ApiDefinition


class ApiRepository(ABC):
    """API 仓库接口"""
    
    @abstractmethod
    async def get_catalog(self) -> ApiCatalog:
        """
        获取 API 目录（Level 1）
        
        Returns:
            ApiCatalog: 包含所有模块的分类列表
        """
        pass
    
    @abstractmethod
    async def get_api_list(self, module: str) -> ApiList:
        """
        获取模块下的 API 列表（Level 2）
        
        Args:
            module: 模块名
            
        Returns:
            ApiList: 该模块下的 API 列表
        """
        pass
    
    @abstractmethod
    async def get_api_detail(self, path: str, method: str) -> Optional[ApiDefinition]:
        """
        获取 API 详细定义（Level 3）
        
        Args:
            path: API 路径
            method: HTTP 方法
            
        Returns:
            ApiDefinition: API 完整定义，如果不存在则返回 None
        """
        pass
    
    @abstractmethod
    async def search_apis(self, keyword: str) -> List[ApiDefinition]:
        """
        根据关键词搜索 API
        
        Args:
            keyword: 搜索关键词
            
        Returns:
            List[ApiDefinition]: 匹配的 API 列表
        """
        pass
