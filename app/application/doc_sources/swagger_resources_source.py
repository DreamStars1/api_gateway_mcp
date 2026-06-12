"""Swagger-Resources 文档源策略。"""

from __future__ import annotations

import os
import warnings
from typing import Any, cast

import httpx

from app.application.doc_sources.base import DocSourceConfig, DocSourceStrategy


def _is_docker_environment() -> bool:
    """检测是否在 Docker 容器内。"""
    if os.path.exists("/.dockerenv"):
        return True
    if os.environ.get("DOCKER_CONTAINER") == "true":
        return True
    try:
        with open("/proc/self/cgroup", encoding="utf-8") as f:
            return "docker" in f.read()
    except (OSError, FileNotFoundError):
        return False


def _normalize_url(url: str) -> str:
    """规范化 URL。"""
    url = url.rstrip("/")
    if _is_docker_environment():
        if "localhost" in url or "127.0.0.1" in url:
            warnings.warn(
                (
                    f"检测到 Docker 环境，但 URL 使用了 localhost 或 127.0.0.1: {url}\n"
                    "如果无法连接，请改为 host.docker.internal 或宿主机 IP"
                ),
                UserWarning,
            )
    else:
        url = url.replace("localhost", "127.0.0.1")
    return url


class SwaggerResourcesSource(DocSourceStrategy):
    """基于 /swagger-resources 的文档源实现。"""

    async def list_modules(self, config: DocSourceConfig) -> list[str]:
        """列出模块名。

        Args:
            config: 文档源配置。

        Returns:
            List[str]: 模块名列表。

        Raises:
            ValueError: 当返回格式不符合预期时抛出。
        """
        resources = await self._fetch_swagger_resources(config)
        return [item["name"] for item in resources]

    async def fetch_module_document(
        self, config: DocSourceConfig, module_name: str
    ) -> dict[str, Any]:
        """拉取指定模块文档。

        Args:
            config: 文档源配置。
            module_name: 模块名。

        Returns:
            Dict[str, Any]: 原始 OpenAPI/Swagger JSON。

        Raises:
            ValueError: 当模块不存在或缺失 location 时抛出。
        """
        resources = await self._fetch_swagger_resources(config)
        matched = next((r for r in resources if r.get("name") == module_name), None)
        if not matched:
            raise ValueError(f"模块 '{module_name}' 不存在")

        location = matched.get("location")
        if not location:
            raise ValueError(f"模块 '{module_name}' 没有 location 信息")

        doc_url = self._resolve_location(_normalize_url(config.base_url), location)
        async with httpx.AsyncClient(trust_env=False) as client:
            response = await client.get(doc_url, timeout=10.0)
            response.raise_for_status()
            return cast(dict[str, Any], response.json())

    async def _fetch_swagger_resources(self, config: DocSourceConfig) -> list[dict[str, Any]]:
        """获取 swagger-resources 列表。"""
        base_url = _normalize_url(config.base_url)
        url = f"{base_url}/swagger-resources"
        async with httpx.AsyncClient(trust_env=False) as client:
            response = await client.get(url, timeout=10.0)
            response.raise_for_status()
            data = response.json()

        if not isinstance(data, list):
            raise ValueError(f"Expected list, got {type(data)}")
        for item in data:
            if not isinstance(item, dict):
                raise ValueError(f"Expected dict, got {type(item)}")
            if "name" not in item:
                raise ValueError("Missing 'name' field in swagger resource")
            if "location" not in item:
                raise ValueError("Missing 'location' field in swagger resource")
        return cast(list[dict[str, Any]], data)

    @staticmethod
    def _resolve_location(base_url: str, location: str) -> str:
        """把 location 解析为完整 URL。"""
        if location.startswith("http://") or location.startswith("https://"):
            return _normalize_url(location)
        if location.startswith("/"):
            return f"{base_url}{location}"
        return f"{base_url}/{location}"
