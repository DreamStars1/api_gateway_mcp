"""透视模块 API 用例

实时从 Swagger 抓取指定模块的接口列表，用于管理界面预览。
"""
import json
import os
import httpx
import warnings
from typing import List, Dict, Any
from prance import ResolvingParser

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
        with open("/proc/self/cgroup", "r", encoding="utf-8") as f:
            if "docker" in f.read():
                return True
    except (FileNotFoundError, IOError):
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
                UserWarning
            )
    else:
        # 非 Docker 环境：将 localhost 转换为 127.0.0.1，避免 Windows IPv6 解析问题
        url = url.replace("localhost", "127.0.0.1")
    
    return url


class PeekModuleApisUseCase:
    """透视模块 API 用例
    
    实时从 Swagger 服务抓取指定模块的接口列表，不保存到数据库。
    用于管理界面的"透视镜"功能。
    
    Attributes:
        base_url: Swagger 服务的基础 URL
    """
    
    def __init__(self, base_url: str):
        """初始化用例
        
        Args:
            base_url: Swagger 服务的基础 URL
        """
        # 规范化 URL，处理 Docker 环境中的 localhost 问题
        self.base_url = _normalize_url(base_url)
    
    async def execute(
        self, 
        module_name: str, 
        cleaned: bool = False
    ) -> List[Dict[str, Any]]:
        """执行用例
        
        实时抓取指定模块的接口列表。
        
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
        # 1. 获取 swagger-resources 找到模块的 location
        swagger_resources = await self._fetch_swagger_resources()
        
        # 2. 查找指定模块
        module_resource = None
        for resource in swagger_resources:
            if resource.get("name") == module_name:
                module_resource = resource
                break
        
        if not module_resource:
            raise ValueError(f"模块 '{module_name}' 不存在")
        
        # 3. 获取模块的 Swagger 文档 location
        location = module_resource.get("location")
        if not location:
            raise ValueError(f"模块 '{module_name}' 没有 location 信息")
        
        # 4. 解析 location 并构建完整的 Swagger URL
        # location 格式示例: "/v2/api-docs?group=followup-aireport"
        swagger_url = self._resolve_location(location)
        
        # 5. 抓取 Swagger JSON（使用 prance 解析 $ref 引用）
        swagger_doc = await self._fetch_and_parse_swagger_doc(swagger_url)
        
        # 6. 解析并提取 API 列表
        api_list = self._extract_api_list(swagger_doc)
        
        # 7. 如果需要清洗，则清洗数据
        if cleaned:
            api_list = clean_api_list(api_list)
        
        return api_list
    
    async def _fetch_swagger_resources(self) -> List[Dict[str, Any]]:
        """获取 swagger-resources 列表"""
        url = f"{self.base_url}/swagger-resources"
        
        try:
            async with httpx.AsyncClient(trust_env=False) as client:
                response = await client.get(url, timeout=10.0)
                response.raise_for_status()
                data = response.json()
                
                if not isinstance(data, list):
                    raise ValueError(f"Expected list, got {type(data)}")
                
                return data
        except httpx.ConnectError as e:
            # 连接失败，提供更详细的错误信息
            error_msg = f"无法连接到 Swagger 服务: {url}"
            if _is_docker_environment() and ("localhost" in url or "127.0.0.1" in url):
                error_msg += (
                    "\n\n在 Docker 环境中，localhost 和 127.0.0.1 指向容器自身，不是宿主机。"
                    "\n请将配置中的 localhost 或 127.0.0.1 改为 host.docker.internal 或宿主机 IP。"
                    "\n例如: SWAGGER_BASE_URL=http://host.docker.internal:8081"
                )
            raise RuntimeError(error_msg) from e
        except httpx.HTTPStatusError as e:
            raise RuntimeError(f"Swagger 服务返回错误: HTTP {e.response.status_code}") from e
        except httpx.RequestError as e:
            raise RuntimeError(f"请求 Swagger 服务失败: {str(e)}") from e
    
    def _resolve_location(self, location: str) -> str:
        """解析 location 并构建完整的 Swagger URL
        
        Args:
            location: 从 swagger-resources 获取的 location，如 "/v2/api-docs?group=followup-aireport"
            
        Returns:
            str: 完整的 Swagger URL（已规范化）
        """
        # location 可能是相对路径或绝对 URL
        if location.startswith("http://") or location.startswith("https://"):
            # 已经是完整 URL，也需要规范化
            return _normalize_url(location)
        elif location.startswith("/"):
            # 相对路径，拼接 base_url（base_url 已经在 __init__ 中规范化过了）
            return f"{self.base_url}{location}"
        else:
            # 其他情况，添加斜杠后拼接
            return f"{self.base_url}/{location}"
    
    async def _fetch_and_parse_swagger_doc(self, url: str) -> Dict[str, Any]:
        """获取并解析 Swagger 文档（使用 prance 处理 $ref 引用）
        
        Args:
            url: Swagger 文档的完整 URL
            
        Returns:
            Dict[str, Any]: 解析后的 Swagger 文档（已解析所有 $ref 引用）
        """
        # 规范化 URL（处理 Docker 环境中的 localhost 问题）
        safe_url = _normalize_url(url)
        
        # 1. 使用 httpx 下载内容（已配置 trust_env=False，不会走代理）
        json_content = ""
        try:
            async with httpx.AsyncClient(trust_env=False) as client:
                response = await client.get(safe_url, timeout=10.0)
                response.raise_for_status()
                # 我们需要文本格式给 Prance，同时也保留 json 对象备用
                json_content = response.text
                raw_swagger = response.json()
        except httpx.ConnectError as e:
            # 连接失败，提供更详细的错误信息
            error_msg = f"无法连接到 Swagger 服务: {safe_url}"
            if _is_docker_environment() and ("localhost" in safe_url or "127.0.0.1" in safe_url):
                error_msg += (
                    "\n\n在 Docker 环境中，localhost 和 127.0.0.1 指向容器自身，不是宿主机。"
                    "\n请将配置中的 localhost 或 127.0.0.1 改为 host.docker.internal 或宿主机 IP。"
                    "\n例如: SWAGGER_BASE_URL=http://host.docker.internal:8081"
                )
            raise RuntimeError(error_msg) from e
        except httpx.HTTPStatusError as e:
            raise RuntimeError(f"Swagger 服务返回错误: HTTP {e.response.status_code}") from e
        except httpx.RequestError as e:
            raise RuntimeError(f"请求 Swagger 服务失败: {str(e)}") from e
        except Exception as e:
            # 其他异常
            raise RuntimeError(f"下载 Swagger 文档失败: {str(e)}") from e
        
        # 1.5. 补全缺失的必需字段（打补丁）
        # 即使 validate=False，底层的 schema 验证器仍然需要核心字段
        if "info" not in raw_swagger:
            raw_swagger["info"] = {}
        if "title" not in raw_swagger.get("info", {}):
            # 尝试从其他字段获取标题，或使用默认值
            title = (
                raw_swagger.get("info", {}).get("description", "") or
                raw_swagger.get("info", {}).get("version", "") or
                "API Documentation"
            )
            raw_swagger["info"]["title"] = title
        
        # 更新 json_content 字符串（用于传给 Prance）
        json_content = json.dumps(raw_swagger, ensure_ascii=False)
        
        # 2. 使用 prance 解析（只负责解析，不负责下载）
        try:
            # validate=False: 不验证文档规范，只解析引用
            # strict=False: 不严格检查，允许一些不规范的地方
            parser = ResolvingParser(
                spec_string=json_content,
                backend='openapi-spec-validator',
                validate=False,
                strict=False
            )
            # 获取解析后的规范（已解析所有 $ref）
            resolved_spec = parser.specification
            return resolved_spec
        except (ValueError, KeyError, AttributeError) as e:
            # 如果 Prance 解析失败（格式错误、缺少字段等），降级返回原始 JSON
            warnings.warn(f"Prance 解析失败，降级使用原始文档: {str(e)}", UserWarning)
            return raw_swagger
        except Exception as e:  # noqa: BLE001
            # 捕获其他可能的异常（如 prance 内部错误），降级返回原始 JSON
            # 这里需要捕获所有异常以确保降级处理，即使 prance 解析失败也能返回原始文档
            warnings.warn(f"Prance 解析出现未知错误，降级使用原始文档: {str(e)}", UserWarning)
            return raw_swagger
    
    def _extract_api_list(self, swagger_doc: Dict[str, Any]) -> List[Dict[str, Any]]:
        """从 Swagger 文档中提取 API 列表（包含完整的参数和响应信息）
        
        Args:
            swagger_doc: Swagger JSON 文档（已解析 $ref）
            
        Returns:
            List[Dict[str, Any]]: API 列表，每个元素包含：
                - path: API 路径
                - method: HTTP 方法
                - summary: 摘要
                - description: 描述
                - tags: 标签列表
                - operationId: 操作 ID
                - parameters: 参数列表（完整保留）
                - requestBody: 请求体（OpenAPI 3.0，如果有）
                - responses: 响应定义（完整保留）
        """
        api_list = []
        paths = swagger_doc.get("paths", {})
        
        for path, path_item in paths.items():
            # path_item 可能包含不同的 HTTP 方法
            if not isinstance(path_item, dict):
                continue
            
            # 遍历所有 HTTP 方法
            for method in ["get", "post", "put", "delete", "patch", "head", "options"]:
                if method in path_item:
                    method_item = path_item[method]
                    
                    # 提取参数（完整保留）
                    parameters = method_item.get("parameters", [])
                    
                    # 提取请求体（OpenAPI 3.0）
                    request_body = method_item.get("requestBody")
                    
                    # 提取响应（完整保留）
                    responses = method_item.get("responses", {})
                    
                    api_def = {
                        "path": path,
                        "method": method.upper(),
                        "summary": method_item.get("summary", ""),
                        "description": method_item.get("description", ""),
                        "tags": method_item.get("tags", []),
                        "operationId": method_item.get("operationId", ""),
                        "parameters": parameters,  # 完整保留参数列表
                        "responses": responses,    # 完整保留响应定义
                    }
                    
                    # 如果有请求体，也添加进去
                    if request_body:
                        api_def["requestBody"] = request_body
                    
                    api_list.append(api_def)
        
        # 按 path 和 method 排序
        api_list.sort(key=lambda x: (x["path"], x["method"]))
        
        return api_list
