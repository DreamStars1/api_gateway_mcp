"""OpenAPI JSON 文档源策略。"""

from __future__ import annotations

from typing import Any, cast

import httpx

from app.application.doc_sources.base import DocSourceConfig, DocSourceStrategy


class OpenApiJsonSource(DocSourceStrategy):
    """固定 openapi.json 地址文档源。"""

    async def list_modules(self, config: DocSourceConfig) -> list[str]:
        """返回默认模块列表。

        Args:
            config: 文档源配置。

        Returns:
            List[str]: 模块名列表。
        """
        module_name = (
            config.default_module_name.strip() if config.default_module_name else "default"
        )
        return [module_name]

    async def fetch_module_document(
        self, config: DocSourceConfig, module_name: str
    ) -> dict[str, Any]:
        """拉取 openapi.json 文档。

        Args:
            config: 文档源配置。
            module_name: 模块名，当前策略仅用于校验默认模块。

        Returns:
            Dict[str, Any]: 原始 OpenAPI JSON。

        Raises:
            ValueError: 当 openapi_url 未配置或 module 不匹配时抛出。
        """
        target_module = (
            config.default_module_name.strip() if config.default_module_name else "default"
        )
        if module_name != target_module:
            raise ValueError(f"模块 '{module_name}' 不存在")
        if not config.openapi_url:
            raise ValueError("openapi_url 未配置，无法读取 OpenAPI 文档")

        async with httpx.AsyncClient(trust_env=False) as client:
            response = await client.get(config.openapi_url, timeout=10.0)
            response.raise_for_status()
            return cast(dict[str, Any], response.json())
