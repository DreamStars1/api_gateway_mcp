"""透视模块 API 用例。

实时从项目配置的文档源抓取指定模块接口列表，用于管理界面预览。
支持 ``swagger_resources`` 与 ``openapi_json`` 两种文档来源。
"""

import json
import os
import warnings
from typing import Any, cast
from urllib.parse import urlparse, urlunparse

from prance import ResolvingParser

from app.application.doc_registry import StrategyRegistry
from app.application.doc_sources.base import DocSourceConfig
from app.application.utils.swagger_cleaner import clean_api_list


def _is_docker_environment() -> bool:
    """检测是否在 Docker 容器中运行

    Returns:
        bool: 如果在 Docker 容器中返回 True，否则返回 False
    """
    # 检查常见的 Docker 环境标识
    if os.path.exists("/.dockerenv"):
        return True
    if os.environ.get("DOCKER_CONTAINER") == "true":
        return True
    # 检查 cgroup（Linux）
    try:
        with open("/proc/self/cgroup", encoding="utf-8") as f:
            if "docker" in f.read():
                return True
    except (OSError, FileNotFoundError):
        pass
    return False


def _normalize_url(url: str) -> str:
    """规范化 URL，处理 Docker 环境中的 localhost 问题

    在 Docker 环境中，localhost 和 127.0.0.1 都指向容器自身，不是宿主机。
    如果配置中使用了 localhost 或 127.0.0.1，应该使用 host.docker.internal。

    Args:
        url: 原始 URL

    Returns:
        str: 规范化后的 URL
    """
    url = url.rstrip("/")

    # 如果在 Docker 环境中，且 URL 包含 localhost 或 127.0.0.1
    if _is_docker_environment():
        if "localhost" in url or "127.0.0.1" in url:
            # 在 Docker 环境中，localhost 和 127.0.0.1 都指向容器自身
            # 如果配置中使用了这些地址，说明配置可能有问题
            # 但我们不能自动替换，因为用户可能确实想访问容器内的服务
            # 这里只做警告，不自动替换
            warnings.warn(
                f"检测到 Docker 环境，但 URL 使用了 localhost 或 127.0.0.1: {url}\n"
                f"如果无法连接，请将配置改为使用 host.docker.internal 或宿主机 IP",
                UserWarning,
            )
    else:
        # 非 Docker 环境：将 localhost 转换为 127.0.0.1，避免 Windows IPv6 解析问题
        url = url.replace("localhost", "127.0.0.1")

    return url


def _rewrite_loopback_hostname_for_docker(url: str) -> str:
    """在 Docker 容器内将 ``localhost`` / ``127.0.0.1`` 换为 ``host.docker.internal``。

    与 ``docker-compose`` 中 ``extra_hosts: host.docker.internal:host-gateway`` 配合，
    使管理 UI 容器内发起的 OpenAPI 请求能到达宿主机上的 API（``openapi_url`` 此前未做
    与 ``base_url`` 相同的规范化，易导致连接指向容器自身）。

    Args:
        url: 原始 URL。

    Returns:
        str: 可能已替换主机名后的 URL。
    """
    if not url or not _is_docker_environment():
        return url
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host not in ("localhost", "127.0.0.1"):
        return url
    port_suffix = f":{parsed.port}" if parsed.port else ""
    userinfo = ""
    if parsed.username or parsed.password:
        userinfo = f"{parsed.username or ''}:{parsed.password or ''}@"
    new_netloc = f"{userinfo}host.docker.internal{port_suffix}"
    return urlunparse(
        (parsed.scheme, new_netloc, parsed.path, parsed.params, parsed.query, parsed.fragment)
    )


class PeekModuleApisUseCase:
    """透视模块 API 用例。

    实时从文档源抓取指定模块接口列表，不保存到数据库。
    用于管理界面的“透视镜”功能，并按项目隔离上下文。

    Attributes:
        base_url: 文档服务基础 URL。
    """

    def __init__(
        self,
        base_url: str,
        project_name: str = "default",
        doc_source_type: str = "swagger_resources",
        openapi_url: str = "",
        default_module_name: str = "default",
    ):
        """初始化用例

        Args:
            base_url: 文档服务基础 URL。
            project_name: 项目名
            doc_source_type: 文档来源类型（swagger_resources/openapi_json）
            openapi_url: openapi.json 完整地址（openapi_json 模式必填）
            default_module_name: openapi_json 模式的默认模块名
        """
        # 规范化 URL，处理 Docker 环境中的 localhost 问题
        self.base_url = _normalize_url(base_url)
        self.project_name = project_name
        self.doc_source_type = doc_source_type
        raw_openapi = (openapi_url or "").strip()
        if raw_openapi:
            self.openapi_url = _rewrite_loopback_hostname_for_docker(
                _normalize_url(raw_openapi.rstrip("/"))
            )
        else:
            self.openapi_url = openapi_url or ""
        self.default_module_name = default_module_name
        self.registry = StrategyRegistry()

    async def execute(self, module_name: str, cleaned: bool = False) -> list[dict[str, Any]]:
        """执行用例

        按配置策略实时抓取指定模块的接口列表。

        Args:
            module_name: 模块名称
            cleaned: 是否清洗数据（去掉通用错误响应，只保留成功响应和必要参数），默认 False

        Returns:
            List[Dict[str, Any]]: API 列表，每个元素包含 path, method, summary
                如果 cleaned=True，返回清洗后的数据（去掉 401/404 等通用错误）

        Raises:
            httpx.HTTPError: 如果 HTTP 请求失败
            ValueError: 如果模块不存在或数据格式不正确
        """
        # 1. 解析策略
        strategies = self.registry.resolve(self.doc_source_type)
        source_config = DocSourceConfig(
            project_name=self.project_name,
            doc_source_type=self.doc_source_type,
            base_url=self.base_url,
            openapi_url=self.openapi_url,
            default_module_name=self.default_module_name,
        )

        # 2. 校验模块存在
        modules = await strategies.source.list_modules(source_config)
        if module_name not in modules:
            raise ValueError(f"模块 '{module_name}' 不存在")

        # 3. 抓取原始文档
        raw_doc = await strategies.source.fetch_module_document(source_config, module_name)

        # 4. 解析引用
        swagger_doc = self._resolve_references(raw_doc)

        # 5. 提取 API 列表
        api_list = cast(
            list[dict[str, Any]],
            strategies.parser.extract_api_list(swagger_doc),
        )

        # 6. 如果需要清洗，则清洗数据
        if cleaned:
            api_list = clean_api_list(api_list)

        return api_list

    def _resolve_references(self, raw_swagger: dict[str, Any]) -> dict[str, Any]:
        """解析文档中的 `$ref`。

        Args:
            raw_swagger: 原始文档 JSON。

        Returns:
            Dict[str, Any]: 解析后的文档。
        """
        json_content = ""
        # 1.5. 补全缺失的必需字段（打补丁）
        # 即使 validate=False，底层的 schema 验证器仍然需要核心字段
        if "info" not in raw_swagger:
            raw_swagger["info"] = {}
        if "title" not in raw_swagger.get("info", {}):
            # 尝试从其他字段获取标题，或使用默认值
            title = (
                raw_swagger.get("info", {}).get("description", "")
                or raw_swagger.get("info", {}).get("version", "")
                or "API Documentation"
            )
            raw_swagger["info"]["title"] = title

        # 更新 json_content 字符串（用于传给 Prance）
        json_content = json.dumps(raw_swagger, ensure_ascii=False)

        # 2. 使用 prance 解析
        try:
            # validate=False: 不验证文档规范，只解析引用
            # strict=False: 不严格检查，允许一些不规范的地方
            parser = ResolvingParser(
                spec_string=json_content,
                backend="openapi-spec-validator",
                validate=False,
                strict=False,
            )
            # 获取解析后的规范（已解析所有 $ref）
            resolved_spec = parser.specification
            return cast(dict[str, Any], resolved_spec)
        except (ValueError, KeyError, AttributeError) as e:
            # 如果 Prance 解析失败（格式错误、缺少字段等），降级返回原始 JSON
            warnings.warn(f"Prance 解析失败，降级使用原始文档: {str(e)}", UserWarning)
            return raw_swagger
        except Exception as e:  # noqa: BLE001
            # 捕获其他可能的异常（如 prance 内部错误），降级返回原始 JSON
            # 这里需要捕获所有异常以确保降级处理，即使 prance 解析失败也能返回原始文档
            warnings.warn(f"Prance 解析出现未知错误，降级使用原始文档: {str(e)}", UserWarning)
            return raw_swagger
