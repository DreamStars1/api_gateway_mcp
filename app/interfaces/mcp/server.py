"""MCP Tool/Resource 定义

定义 MCP 服务器的资源和工具，供 LLM 调用内部业务 API。
"""

import sys
from pathlib import Path

# 强制将项目根目录添加到 Python 搜索路径
# 获取当前文件所在目录，向上查找项目根目录
_current_file = Path(__file__).resolve()
# server.py 位于 app/interfaces/mcp/，向上四级到项目根目录
# parent -> app/interfaces/mcp/
# parent.parent -> app/interfaces/
# parent.parent.parent -> app/
# parent.parent.parent.parent -> 项目根目录 (D:\api_gateway_mcp)
_project_root = _current_file.parent.parent.parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from typing import Any, cast

import httpx
from mcp.server.fastmcp import FastMCP

from app.application.use_cases.list_modules import ListModulesUseCase
from app.application.use_cases.peek_module_apis import PeekModuleApisUseCase
from app.application.use_cases.refresh_registry import RefreshRegistryUseCase
from app.application.utils.datetime_display import (
    format_beijing_hhmm,
    format_beijing_iso_offset,
)
from app.infrastructure.adapters.database_repo import DatabaseRepository
from app.infrastructure.adapters.service_discovery import ServiceDiscovery
from app.infrastructure.config import settings

# 初始化 MCP 服务器
mcp = FastMCP("API Gateway MCP Server")


# 初始化依赖
def get_db_repo() -> DatabaseRepository:
    """获取数据库仓库实例。

    Returns:
        DatabaseRepository: 数据库仓库对象。
    """
    db_path = settings.project_root / "data" / "api_gateway.db"
    return DatabaseRepository(str(db_path))


def _resolve_project_runtime_config(project_name: str | None) -> tuple[str, str, str, str]:
    """解析项目运行时配置。

    Args:
        project_name: 目标项目名，为空时回退到 default 项目。

    Returns:
        Tuple[str, str, str, str]:
            - 目标项目名
            - 文档来源类型
            - 文档基础地址
            - openapi 文档地址
    """
    target_project = project_name or settings.default_project_name
    db_repo = get_db_repo()
    project_cfg = db_repo.get_project(target_project)
    if project_cfg is None:
        return (
            target_project,
            settings.doc_source_type,
            settings.get_swagger_base_url(),
            settings.openapi_doc_url,
        )

    doc_source_type = project_cfg.get("doc_source_type") or settings.doc_source_type
    doc_base_url = project_cfg.get("doc_base_url") or settings.get_swagger_base_url()
    openapi_url = project_cfg.get("openapi_url") or settings.openapi_doc_url
    return target_project, doc_source_type, doc_base_url, openapi_url


def get_list_modules_uc() -> ListModulesUseCase:
    """获取列出模块用例实例。

    Returns:
        ListModulesUseCase: 模块列表用例实例。
    """
    db_repo = get_db_repo()
    return ListModulesUseCase(db_repo)


def get_peek_module_apis_uc(project_name: str | None = None) -> PeekModuleApisUseCase:
    """获取透视模块 API 用例实例。

    Args:
        project_name: 目标项目名，为空时回退到 default 项目。

    Returns:
        PeekModuleApisUseCase: 模块 API 透视用例实例。
    """
    target_project, doc_source_type, doc_base_url, openapi_url = _resolve_project_runtime_config(
        project_name
    )
    return PeekModuleApisUseCase(
        base_url=doc_base_url,
        project_name=target_project,
        doc_source_type=doc_source_type,
        openapi_url=openapi_url,
        default_module_name=settings.default_module_name,
    )


def get_refresh_registry_uc(project_name: str | None = None) -> RefreshRegistryUseCase:
    """获取刷新注册表用例实例。

    Args:
        project_name: 目标项目名，为空时回退到 default 项目。

    Returns:
        RefreshRegistryUseCase: 模块注册同步用例实例。
    """
    db_repo = get_db_repo()
    target_project, doc_source_type, doc_base_url, openapi_url = _resolve_project_runtime_config(
        project_name
    )
    service_discovery = ServiceDiscovery(base_url=doc_base_url, db_repo=db_repo)
    service_discovery.configure_source(
        doc_source_type=doc_source_type,
        openapi_url=openapi_url,
        default_module_name=settings.default_module_name,
        project_name=target_project,
    )
    return RefreshRegistryUseCase(service_discovery=service_discovery)


@mcp.resource("mcp://gateway/modules")
async def list_modules() -> str:
    """列出所有已发布的模块

    返回所有在 Streamlit 管理界面中勾选发布的模块列表。
    只返回 is_active=1 AND manual_control=1 的模块。

    Returns:
        str: JSON 格式的模块列表，包含引导信息和简化的模块信息
    """
    try:
        use_case = get_list_modules_uc()
        modules = use_case.execute(
            project_name=settings.default_project_name
        )  # 同步调用，不需要 await

        # 转换为 LLM 友好的格式（updated 为北京时间 HH:MM）
        modules_list = []
        for module in modules:
            modules_list.append(
                {
                    "name": module.name,
                    "status": "Online",  # 所有返回的模块都是活跃的
                    "updated": format_beijing_hhmm(module.last_check_time),
                }
            )

        result = {
            "instruction": (
                "这是当前业务系统的服务目录。\n"
                "第一步（必须）：使用资源 'mcp://gateway/docs/{module_name}' 或 "
                "'mcp://gateway/projects/{project}/docs/{module_name}' 获取接口定义。\n"
                "第二步（根据用户意图选择）：\n"
                "  - 场景A（写代码）：如果用户是开发前端或对接，请根据文档直接生成前端代码，根据项目技术栈选择生成 js/ts 代码，无需调用。\n"
                "  - 场景B（调试/验证）：如果用户想测试接口通不通，或者看真实数据，请使用工具 'call_gateway_api' 发起请求。"
            ),
            "project": settings.default_project_name,
            "count": len(modules_list),
            "modules": modules_list,
        }

        import json

        return json.dumps(result, ensure_ascii=False, indent=2)
    except Exception as e:
        import json

        return json.dumps({"error": f"获取模块列表失败: {str(e)}"}, ensure_ascii=False)


@mcp.resource("mcp://gateway/projects/{project}/modules")
async def list_modules_by_project(project: str) -> str:
    """按项目列出已发布模块。

    Args:
        project: 项目名。

    Returns:
        str: JSON 字符串，包含项目下可用模块列表。
    """
    try:
        use_case = get_list_modules_uc()
        modules = use_case.execute(project_name=project)

        modules_list = []
        for module in modules:
            modules_list.append(
                {
                    "name": module.name,
                    "status": "Online",
                    "updated": format_beijing_hhmm(module.last_check_time),
                }
            )

        import json

        return json.dumps(
            {"project": project, "count": len(modules_list), "modules": modules_list},
            ensure_ascii=False,
            indent=2,
        )
    except Exception as e:
        import json

        return json.dumps({"error": f"获取模块列表失败: {str(e)}"}, ensure_ascii=False)


@mcp.resource("mcp://gateway/docs/{module}")
async def get_module_docs(module: str) -> str:
    """动态抓取指定模块文档（已清洗）。

    使用 PeekModuleApisUseCase 按项目配置的文档来源实时抓取 API 定义。
    返回的数据已经过清洗，去掉了通用错误响应（401、404等），只保留：
    - 成功响应（200、201等）的数据结构
    - 必要的参数定义
    - 业务错误（400等）

    Args:
        module: 模块名称，例如 "User", "Order" 等

    Returns:
        str: JSON 格式的模块 API 列表，包含清洗后的参数和响应定义
    """
    try:
        use_case = get_peek_module_apis_uc(settings.default_project_name)
        # 使用 cleaned=True 获取清洗后的数据
        api_list = await use_case.execute(module, cleaned=True)

        # 转换为 JSON 格式
        result = {
            "project": settings.default_project_name,
            "module": module,
            "note": "数据已清洗，只保留成功响应和必要参数，通用错误（401/404等）已过滤",
            "apis": api_list,
        }

        import json

        return json.dumps(result, ensure_ascii=False, indent=2)
    except ValueError as e:
        import json

        return json.dumps({"error": str(e)}, ensure_ascii=False)
    except Exception as e:
        import json

        return json.dumps({"error": f"获取模块文档失败: {str(e)}"}, ensure_ascii=False)


@mcp.resource("mcp://gateway/projects/{project}/docs/{module}")
async def get_module_docs_by_project(project: str, module: str) -> str:
    """按项目抓取指定模块文档。

    Args:
        project: 项目名。
        module: 模块名。

    Returns:
        str: JSON 字符串，包含清洗后的模块 API 定义列表。
    """
    try:
        use_case = get_peek_module_apis_uc(project)
        api_list = await use_case.execute(module, cleaned=True)
        import json

        return json.dumps(
            {
                "project": project,
                "module": module,
                "note": "数据已清洗，只保留成功响应和必要参数",
                "apis": api_list,
            },
            ensure_ascii=False,
            indent=2,
        )
    except ValueError as e:
        import json

        return json.dumps({"error": str(e)}, ensure_ascii=False)
    except Exception as e:
        import json

        return json.dumps({"error": f"获取模块文档失败: {str(e)}"}, ensure_ascii=False)


@mcp.resource("mcp://gateway/changes/{module}")
async def get_module_changes(module: str) -> str:
    """获取指定模块的 API 变更信息

    返回模块最近的变更日志，包括变更的接口列表和详细变更信息。
    用于 Cursor 等 IDE 工具自动修复代码。

    Args:
        module: 模块名称，例如 "User", "Order" 等

    Returns:
        str: JSON 格式的变更信息，包含变更统计、变更的接口列表和详细变更内容
    """
    try:
        db_repo = get_db_repo()

        # 获取最新的变更日志（最近一条）
        change_logs = db_repo.get_change_logs(
            module, limit=1, project_name=settings.default_project_name
        )

        if not change_logs:
            import json

            return json.dumps(
                {
                    "module": module,
                    "project": settings.default_project_name,
                    "has_changes": False,
                    "message": f"模块 {module} 暂无变更记录",
                },
                ensure_ascii=False,
                indent=2,
            )

        latest_change = change_logs[0]
        diff_content = latest_change["diff_content"]
        created_at = latest_change["created_at"]

        # 解析变更内容，提取接口列表
        changed_apis = []
        lines = diff_content.split("\n")

        for line in lines:
            line = line.strip()
            if line.startswith("+ ") and ("/api/" in line or "/v" in line):
                # 新增接口
                api_path = (
                    line.replace("+ ", "").split()[0] if " " in line else line.replace("+ ", "")
                )
                if api_path.startswith("/"):
                    changed_apis.append({"type": "added", "path": api_path})
            elif line.startswith("- ") and ("/api/" in line or "/v" in line):
                # 删除接口
                api_path = (
                    line.replace("- ", "").split()[0] if " " in line else line.replace("- ", "")
                )
                if api_path.startswith("/"):
                    changed_apis.append({"type": "removed", "path": api_path})
            elif line.startswith("~ ") and ("/api/" in line or "/v" in line):
                # 修改接口
                api_path = (
                    line.replace("~ ", "").split()[0] if " " in line else line.replace("~ ", "")
                )
                if api_path.startswith("/"):
                    changed_apis.append({"type": "modified", "path": api_path})

        import json

        return json.dumps(
            {
                "module": module,
                "project": settings.default_project_name,
                "has_changes": True,
                "change_time": format_beijing_iso_offset(created_at),
                "changed_apis": changed_apis,
                "change_count": len(changed_apis),
                "full_change_log": diff_content,
                "instruction": (
                    "根据上述变更信息，请：\n"
                    "1. 检查代码中是否有使用这些变更的接口\n"
                    "2. 对于新增接口：检查是否需要添加新的调用代码\n"
                    "3. 对于删除接口：移除相关调用代码\n"
                    "4. 对于修改接口：更新参数、返回值等相关代码\n"
                    "5. 使用 'mcp://gateway/api/{module}/{path}/{method}' 获取接口的最新定义"
                ),
            },
            ensure_ascii=False,
            indent=2,
        )

    except Exception as e:
        import json

        return json.dumps({"error": f"获取变更信息失败: {str(e)}"}, ensure_ascii=False)


@mcp.resource("mcp://gateway/projects/{project}/changes/{module}")
async def get_module_changes_by_project(project: str, module: str) -> str:
    """按项目获取模块变更信息。

    Args:
        project: 项目名。
        module: 模块名。

    Returns:
        str: JSON 字符串，包含最近一次变更日志（若存在）。
    """
    try:
        db_repo = get_db_repo()
        change_logs = db_repo.get_change_logs(module, limit=1, project_name=project)
        import json

        if not change_logs:
            return json.dumps(
                {
                    "project": project,
                    "module": module,
                    "has_changes": False,
                    "message": f"模块 {module} 暂无变更记录",
                },
                ensure_ascii=False,
                indent=2,
            )
        latest_change = change_logs[0]
        return json.dumps(
            {
                "project": project,
                "module": module,
                "has_changes": True,
                "change_time": format_beijing_iso_offset(latest_change["created_at"]),
                "full_change_log": latest_change["diff_content"],
            },
            ensure_ascii=False,
            indent=2,
        )
    except Exception as e:
        import json

        return json.dumps({"error": f"获取变更信息失败: {str(e)}"}, ensure_ascii=False)


@mcp.resource("mcp://gateway/api/{module}/{path}/{method}")
async def get_api_detail(module: str, path: str, method: str) -> str:
    """查询单个接口的详细定义

    查询指定模块下单个接口的完整定义。在接口变更时可以单独查询。
    返回的数据已经过清洗，去掉了通用错误响应。

    Args:
        module: 模块名称，例如 "User", "Order" 等
        path: API 路径，例如 "/api/users/{id}"
        method: HTTP 方法，例如 "GET", "POST" 等（不区分大小写）

    Returns:
        str: JSON 格式的接口详细定义，包含清洗后的参数和响应定义
    """
    try:
        use_case = get_peek_module_apis_uc(settings.default_project_name)
        # 获取清洗后的 API 列表
        api_list = await use_case.execute(module, cleaned=True)

        # 查找匹配的接口（path 和 method 都要匹配）
        method_upper = method.upper()
        matched_api = None
        for api in api_list:
            if api.get("path") == path and api.get("method") == method_upper:
                matched_api = api
                break

        if not matched_api:
            import json

            return json.dumps(
                {
                    "error": f"接口不存在: {method_upper} {path}",
                    "module": module,
                    "suggestion": f"使用 'mcp://gateway/docs/{module}' 查看该模块下的所有接口",
                },
                ensure_ascii=False,
                indent=2,
            )

        import json

        return json.dumps(
            {
                "project": settings.default_project_name,
                "module": module,
                "note": "数据已清洗，只保留成功响应和必要参数",
                "api": matched_api,
            },
            ensure_ascii=False,
            indent=2,
        )
    except ValueError as e:
        import json

        return json.dumps({"error": str(e)}, ensure_ascii=False)
    except Exception as e:
        import json

        return json.dumps({"error": f"获取接口详情失败: {str(e)}"}, ensure_ascii=False)


@mcp.resource("mcp://gateway/projects/{project}/api/{module}/{path}/{method}")
async def get_api_detail_by_project(project: str, module: str, path: str, method: str) -> str:
    """按项目查询单个接口详细定义。

    Args:
        project: 项目名。
        module: 模块名。
        path: API 路径。
        method: HTTP 方法。

    Returns:
        str: JSON 字符串，包含目标接口的详细定义。
    """
    try:
        use_case = get_peek_module_apis_uc(project)
        api_list = await use_case.execute(module, cleaned=True)
        method_upper = method.upper()
        matched_api = None
        for api in api_list:
            if api.get("path") == path and api.get("method") == method_upper:
                matched_api = api
                break
        import json

        if not matched_api:
            return json.dumps(
                {
                    "error": f"接口不存在: {method_upper} {path}",
                    "project": project,
                    "module": module,
                },
                ensure_ascii=False,
                indent=2,
            )
        return json.dumps(
            {
                "project": project,
                "module": module,
                "note": "数据已清洗，只保留成功响应和必要参数",
                "api": matched_api,
            },
            ensure_ascii=False,
            indent=2,
        )
    except ValueError as e:
        import json

        return json.dumps({"error": str(e)}, ensure_ascii=False)
    except Exception as e:
        import json

        return json.dumps({"error": f"获取接口详情失败: {str(e)}"}, ensure_ascii=False)


@mcp.tool(name="call_gateway_api")
async def call_api(
    method: str,
    module_name: str,
    path: str,
    project_name: str | None = None,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    body: Any | None = None,
) -> str:
    """(Debug Only) 通用的 HTTP 网关调用工具

    ⚠️ 注意：此工具会发起真实的网络请求。
    仅在用户明确要求"调试"、"测试"、"验证"接口，或需要获取真实数据样本时使用。
    如果是编写代码，请只参考文档 (Resources)，不要执行此工具。

    Args:
        method: HTTP 方法（GET, POST, PUT, DELETE, PATCH 等），必须大写
        module_name: 模块名称，例如 "User", "Order" 等
        path: API 路径，例如 "/api/users/123" 或 "/api/users"
        project_name: 项目名，默认使用 default 项目
        headers: 可选的请求头字典
        params: 可选的查询参数字典
        body: 可选的请求体（可以是字典、字符串等）

    Returns:
        str: JSON 格式的响应结果，包含 status_code, headers, body 等字段

    Example:
        ```python
        # GET 请求（调试/验证）
        result = await call_gateway_api(
            method="GET",
            module_name="User",
            path="/api/users/123",
            headers={"Authorization": "Bearer token"}
        )

        # POST 请求（测试接口）
        result = await call_gateway_api(
            method="POST",
            module_name="User",
            path="/api/users",
            headers={"Content-Type": "application/json"},
            body={"name": "John", "email": "john@example.com"}
        )
        ```
    """
    try:
        # 1. 检查模块权限：确保模块已发布（is_active=1 AND manual_control=1）
        db_repo = get_db_repo()
        target_project = project_name or settings.default_project_name
        module = db_repo.get_module_by_name(module_name, project_name=target_project)

        if not module:
            import json

            return json.dumps(
                {
                    "error": f"模块 '{module_name}' 不存在",
                    "project": target_project,
                    "status_code": 404,
                },
                ensure_ascii=False,
                indent=2,
            )

        if not module.is_active or not module.manual_control:
            import json

            return json.dumps(
                {
                    "error": f"模块 '{module_name}' 未发布或未激活，无法调用",
                    "project": target_project,
                    "status_code": 403,
                    "module_status": {
                        "is_active": module.is_active,
                        "manual_control": module.manual_control,
                    },
                },
                ensure_ascii=False,
                indent=2,
            )

        # 2. 构建完整的 URL（优先使用项目专属 base url）
        # 项目有 doc_base_url 时优先使用；未配置时回退到全局 API_BASE_URL
        project_cfg = db_repo.get_project(target_project)
        if project_cfg and project_cfg.get("doc_base_url"):
            project_base_url = str(project_cfg["doc_base_url"])
        else:
            project_base_url = settings.api_base_url
        # 非 Docker 场景下使用 127.0.0.1 避免 Windows IPv6 解析问题
        base_url = project_base_url.replace("localhost", "127.0.0.1")
        # 确保 path 以 / 开头
        if not path.startswith("/"):
            path = "/" + path
        # 拼接 URL
        url = f"{base_url.rstrip('/')}{path}"
        # 准备请求头
        request_headers = dict(headers) if headers else {}

        # 如果配置了认证 Token，自动注入
        if settings.api_auth_token:
            auth_header = settings.api_auth_header
            auth_prefix = settings.api_auth_prefix
            if auth_prefix:
                auth_value = f"{auth_prefix} {settings.api_auth_token}"
            else:
                auth_value = settings.api_auth_token

            # 只有在没有手动设置认证头时才自动注入
            if auth_header not in request_headers:
                request_headers[auth_header] = auth_value

        # 发送 HTTP 请求
        async with httpx.AsyncClient(
            trust_env=False,  # 禁用代理
            timeout=httpx.Timeout(
                connect=settings.http_connect_timeout, read=settings.http_read_timeout
            ),
        ) as client:
            # 准备请求参数
            request_kwargs = {
                "method": method.upper(),
                "url": url,
                "headers": request_headers,
                "params": params,
            }

            # 处理请求体
            if body is not None:
                content_type = request_headers.get("Content-Type", "application/json")
                if isinstance(body, dict) and content_type == "application/json":
                    # JSON 请求体
                    request_kwargs["json"] = body
                elif isinstance(body, str):
                    # 字符串请求体
                    request_kwargs["content"] = body
                else:
                    # 其他类型，尝试序列化
                    import json

                    request_kwargs["content"] = json.dumps(body, ensure_ascii=False)

            response = await client.request(**cast(Any, request_kwargs))

            # 读取响应体
            response_body = response.text

            # 响应大小限制（50KB）
            max_size = settings.max_response_size
            if len(response_body) > max_size:
                response_body = (
                    response_body[:max_size] + f"\n...(truncated, size > {max_size} bytes)"
                )

            # 构建返回结果
            result = {
                "status_code": response.status_code,
                "headers": dict(response.headers),
                "body": response_body,
                "url": str(response.url),
            }

            # 尝试解析 JSON 响应
            try:
                import json

                result["body_json"] = json.loads(response_body)
            except (json.JSONDecodeError, ValueError):
                pass

            import json

            return json.dumps(result, ensure_ascii=False, indent=2)

    except httpx.HTTPStatusError as e:
        # HTTP 错误（4xx, 5xx）
        max_size = settings.max_response_size
        error_body = e.response.text
        if len(error_body) > max_size:
            error_body = error_body[:max_size] + f"\n...(truncated, size > {max_size} bytes)"

        error_result = {
            "error": f"HTTP {e.response.status_code}",
            "status_code": e.response.status_code,
            "body": error_body,
        }
        import json

        return json.dumps(error_result, ensure_ascii=False, indent=2)
    except httpx.RequestError as e:
        # 网络错误
        error_result = {"error": f"请求失败: {str(e)}", "type": type(e).__name__}
        import json

        return json.dumps(error_result, ensure_ascii=False, indent=2)
    except Exception as e:
        # 其他错误
        error_result = {"error": f"调用 API 失败: {str(e)}", "type": type(e).__name__}
        import json

        return json.dumps(error_result, ensure_ascii=False, indent=2)
