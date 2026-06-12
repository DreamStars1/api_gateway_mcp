"""文档源策略抽象。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class DocSourceConfig:
    """文档源运行时配置。

    Attributes:
        project_name: 项目名，当前版本默认 ``default``。
        doc_source_type: 文档来源类型，如 ``swagger_resources``、``openapi_json``。
        base_url: 服务基础地址（swagger-resources 模式常用）。
        openapi_url: OpenAPI 文档完整地址（openapi.json 模式常用）。
        default_module_name: 非分组文档默认模块名。
        source_config: 扩展配置，供不同策略按需读取。
    """

    project_name: str = "default"
    doc_source_type: str = "swagger_resources"
    base_url: str = ""
    openapi_url: str = ""
    default_module_name: str = "default"
    source_config: dict[str, Any] = field(default_factory=dict)


class DocSourceStrategy(ABC):
    """文档源策略协议。"""

    @abstractmethod
    async def list_modules(self, config: DocSourceConfig) -> list[str]:
        """返回当前文档源可用的模块名列表。

        Args:
            config: 文档源运行时配置。

        Returns:
            List[str]: 可用模块名列表。

        Raises:
            NotImplementedError: 子类未实现该方法时抛出。
        """
        raise NotImplementedError

    @abstractmethod
    async def fetch_module_document(
        self, config: DocSourceConfig, module_name: str
    ) -> dict[str, Any]:
        """获取指定模块的原始文档。

        Args:
            config: 文档源运行时配置。
            module_name: 目标模块名。

        Returns:
            Dict[str, Any]: 模块对应的原始 OpenAPI/Swagger 文档。

        Raises:
            NotImplementedError: 子类未实现该方法时抛出。
        """
        raise NotImplementedError
