"""依赖注入容器

本模块实现依赖注入容器，负责组装所有组件。
使用单例模式确保全局唯一实例。
"""
from typing import Optional
from app.infrastructure.config import settings
from app.infrastructure.adapters.file_repo import FileApiRepository
from app.infrastructure.adapters.http_executor import HttpxApiExecutor
from app.domain import ApiRepository, ApiExecutor
from app.application.use_cases.get_catalog import GetCatalogUseCase
from app.application.use_cases.get_api_list import GetApiListUseCase
from app.application.use_cases.get_api_detail import GetApiDetailUseCase
from app.application.use_cases.invoke_api import InvokeApiUseCase
from aiolimiter import AsyncLimiter


class Container:
    """依赖注入容器 - 单例模式
    
    负责组装和初始化所有组件，包括：
    - 限流器（AsyncLimiter）
    - 基础设施适配器（FileApiRepository, HttpxApiExecutor）
    - 用例（GetCatalogUseCase, GetApiListUseCase, GetApiDetailUseCase, InvokeApiUseCase）
    
    使用单例模式确保全局唯一实例，避免重复初始化。
    
    Attributes:
        _instance (Optional[Container]): 单例实例
        _initialized (bool): 初始化标志，防止重复初始化
        _limiter (AsyncLimiter): 限流器实例
        _api_repository (ApiRepository): API 仓库实例
        _api_executor (ApiExecutor): API 执行器实例
        _get_catalog_use_case (GetCatalogUseCase): 目录查询用例
        _get_api_list_use_case (GetApiListUseCase): API 列表查询用例
        _get_api_detail_use_case (GetApiDetailUseCase): API 详情查询用例
        _invoke_api_use_case (InvokeApiUseCase): API 调用用例
    
    Note:
        初始化顺序：
        1. 限流器
        2. 基础设施适配器
        3. 用例（依赖适配器）
    """
    
    _instance: Optional['Container'] = None
    
    def __new__(cls):
        """创建单例实例
        
        Returns:
            Container: 单例实例
        """
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        """初始化容器
        
        初始化所有组件，包括限流器、适配器和用例。
        使用 _initialized 标志防止重复初始化。
        """
        if self._initialized:
            return
        
        # 初始化限流器
        self._limiter = AsyncLimiter(
            max_rate=settings.rate_limit_max,
            time_period=1.0 / settings.rate_limit_per_second
        )
        
        # 初始化基础设施适配器
        self._api_repository: ApiRepository = FileApiRepository(
            doc_path=settings.swagger_doc_path
        )
        
        self._api_executor: ApiExecutor = HttpxApiExecutor(
            base_url=settings.api_base_url,
            auth_token=settings.api_auth_token,
            auth_header=settings.api_auth_header,
            auth_prefix=settings.api_auth_prefix,
            connect_timeout=settings.http_connect_timeout,
            read_timeout=settings.http_read_timeout,
            max_response_size=settings.max_response_size
        )
        
        # 初始化用例
        self._get_catalog_use_case = GetCatalogUseCase(
            repository=self._api_repository
        )
        
        self._get_api_list_use_case = GetApiListUseCase(
            repository=self._api_repository
        )
        
        self._get_api_detail_use_case = GetApiDetailUseCase(
            repository=self._api_repository
        )
        
        self._invoke_api_use_case = InvokeApiUseCase(
            repository=self._api_repository,
            executor=self._api_executor,
            limiter=self._limiter
        )
        
        self._initialized = True
    
    @property
    def limiter(self) -> AsyncLimiter:
        """获取限流器实例
        
        Returns:
            AsyncLimiter: 限流器实例，用于控制请求速率
        """
        return self._limiter
    
    @property
    def get_catalog_use_case(self) -> GetCatalogUseCase:
        """获取目录查询用例（Level 1）
        
        Returns:
            GetCatalogUseCase: 目录查询用例实例，用于获取 API 模块列表
        """
        return self._get_catalog_use_case
    
    @property
    def get_api_list_use_case(self) -> GetApiListUseCase:
        """获取 API 列表查询用例（Level 2）
        
        Returns:
            GetApiListUseCase: API 列表查询用例实例，用于获取模块下的 API 列表
        """
        return self._get_api_list_use_case
    
    @property
    def get_api_detail_use_case(self) -> GetApiDetailUseCase:
        """获取 API 详情查询用例（Level 3）
        
        Returns:
            GetApiDetailUseCase: API 详情查询用例实例，用于获取完整的 API 定义
        """
        return self._get_api_detail_use_case
    
    @property
    def invoke_api_use_case(self) -> InvokeApiUseCase:
        """获取 API 调用用例
        
        Returns:
            InvokeApiUseCase: API 调用用例实例，用于执行 API 调用
        """
        return self._invoke_api_use_case
