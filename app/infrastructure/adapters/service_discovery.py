"""服务发现实现

从 /swagger-resources 获取 API Group 列表并同步到数据库。
"""

from typing import Any

import httpx

from app.application.doc_registry import StrategyRegistry
from app.application.doc_sources.base import DocSourceConfig
from app.infrastructure.adapters.database_repo import DatabaseRepository


class ServiceDiscovery:
    """服务发现

    负责从后端服务的 /swagger-resources 接口获取 API Group 列表，
    并同步更新到数据库。

    Attributes:
        base_url: Swagger 服务的基础 URL
        db_repo: 数据库仓库实例
    """

    def __init__(self, base_url: str, db_repo: DatabaseRepository):
        """初始化服务发现

        Args:
            base_url: Swagger 服务的基础 URL，如 "http://localhost:8080"
            db_repo: 数据库仓库实例
        """
        self.base_url = base_url.rstrip("/")
        self.db_repo = db_repo
        self.doc_source_type = "swagger_resources"
        self.openapi_url = ""
        self.default_module_name = "default"
        self.project_name = "default"
        self.registry = StrategyRegistry()

    def configure_source(
        self,
        doc_source_type: str = "swagger_resources",
        openapi_url: str = "",
        default_module_name: str = "default",
        project_name: str = "default",
    ) -> None:
        """配置文档来源策略。

        Args:
            doc_source_type: 文档来源类型。
            openapi_url: openapi.json 地址。
            default_module_name: openapi.json 模式默认模块名。
            project_name: 项目名。
        """
        self.doc_source_type = doc_source_type
        self.openapi_url = openapi_url
        self.default_module_name = default_module_name
        self.project_name = project_name

    async def discover_and_sync(self) -> None:
        """执行服务发现并同步到数据库

        流程：
        1. 访问 /swagger-resources 获取 API Group 列表
        2. 解析 JSON，提取模块名称
        3. 对比数据库中的现有模块
        4. 识别新增模块：插入数据库，is_active=1, manual_control=0
        5. 识别删除模块：标记为 is_active=0
        6. 更新现有模块的 last_check_time

        Raises:
            httpx.HTTPError: 如果 HTTP 请求失败
            ValueError: 如果 JSON 解析失败
        """
        # 1. 获取模块列表（通过文档源策略）
        strategies = self.registry.resolve(self.doc_source_type)
        source_config = DocSourceConfig(
            project_name=self.project_name,
            doc_source_type=self.doc_source_type,
            base_url=self.base_url,
            openapi_url=self.openapi_url,
            default_module_name=self.default_module_name,
        )
        discovered_module_names = set(await strategies.source.list_modules(source_config))

        # 3. 获取数据库中的现有模块
        existing_modules = self.db_repo.get_modules(
            include_inactive=True,
            project_name=self.project_name,
        )
        existing_module_names = {module.name for module in existing_modules}

        # 4. 识别新增模块（在 discovered 中但不在 existing 中）
        new_module_names = discovered_module_names - existing_module_names
        for name in new_module_names:
            # 新发现的模块：is_active=1, manual_control=0（默认不提供服务）
            self.db_repo.insert_module(
                name=name,
                is_active=True,
                manual_control=False,
                project_name=self.project_name,
            )

        # 5. 识别删除模块（在 existing 中但不在 discovered 中）
        removed_module_names = existing_module_names - discovered_module_names
        for name in removed_module_names:
            # 删除的模块：标记为 is_active=0
            self.db_repo.update_module_status(
                name=name, is_active=False, project_name=self.project_name
            )

        # 6. 更新现有模块的检查时间（在 discovered 中的模块）
        for name in discovered_module_names:
            if name in existing_module_names:
                # 如果模块已存在且仍然在 discovered 中，更新检查时间
                # 如果之前被标记为不活跃，现在重新出现，应该重新激活
                existing_module = self.db_repo.get_module_by_name(
                    name, project_name=self.project_name
                )
                if existing_module and not existing_module.is_active:
                    # 重新激活
                    self.db_repo.update_module_status(
                        name=name, is_active=True, project_name=self.project_name
                    )
                # 更新检查时间
                self.db_repo.update_module_check_time(name=name, project_name=self.project_name)

    async def _fetch_swagger_resources(self) -> list[dict[str, Any]]:
        """从 /swagger-resources 获取 API Group 列表

        Returns:
            List[Dict[str, Any]]: API Group 列表，每个元素包含 name, location, swaggerVersion

        Raises:
            httpx.HTTPError: 如果 HTTP 请求失败
            ValueError: 如果响应不是有效的 JSON 或格式不正确
        """
        url = f"{self.base_url}/swagger-resources"

        # 使用 trust_env=False 禁用代理，避免读取系统代理配置
        async with httpx.AsyncClient(trust_env=False) as client:
            response = await client.get(url, timeout=10.0)
            response.raise_for_status()

            data = response.json()

            # 验证数据格式
            if not isinstance(data, list):
                raise ValueError(f"Expected list, got {type(data)}")

            # 验证每个元素都有 name 和 location
            for item in data:
                if not isinstance(item, dict):
                    raise ValueError(f"Expected dict, got {type(item)}")
                if "name" not in item:
                    raise ValueError("Missing 'name' field in swagger resource")
                if "location" not in item:
                    raise ValueError("Missing 'location' field in swagger resource")

            return data
