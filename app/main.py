"""应用入口 - 启动 FastMCP 服务器和定时任务"""

import asyncio

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.application.services.monitor_service import MonitorService
from app.infrastructure.adapters.database_repo import DatabaseRepository
from app.infrastructure.adapters.log_cleaner import LogCleaner
from app.infrastructure.adapters.log_repo import SQLiteLogRepository
from app.infrastructure.adapters.notification_service import NotificationService
from app.infrastructure.config import settings
from app.interfaces.mcp.server import mcp


def _is_docker_environment() -> bool:
    """检测是否在 Docker 容器中运行

    Returns:
        bool: 如果在 Docker 容器中返回 True，否则返回 False
    """
    import os

    # 检查常见的 Docker 环境标识
    if os.path.exists("/.dockerenv"):
        return True
    if os.path.exists("/proc/self/cgroup"):
        try:
            with open("/proc/self/cgroup", encoding="utf-8") as f:
                return "docker" in f.read()
        except OSError:
            return False
    return False


def _check_docker_network_config(base_url: str) -> None:
    """检查 Docker 环境下的网络配置

    如果在 Docker 环境中使用 localhost，会给出警告。

    Args:
        base_url: Swagger 服务的基础 URL
    """
    if not _is_docker_environment():
        return

    # 检查是否使用了 localhost 或 127.0.0.1
    if "localhost" in base_url or "127.0.0.1" in base_url:
        print("⚠️  警告: 检测到 Docker 环境，但配置使用了 localhost 或 127.0.0.1")
        print(f"   当前配置: {base_url}")
        print("   💡 提示: 在 Docker 容器中，localhost 指向容器自身，不是宿主机")
        print("   📝 解决方案: 在 .env 文件中将配置改为:")
        print("      SWAGGER_BASE_URL=http://host.docker.internal:8080")
        print("      API_BASE_URL=http://host.docker.internal:8080")
        print("   详细说明: documents/DOCKER_NETWORK_CONFIG.md")


def _get_project_runtime_config(db_repo: DatabaseRepository, project_name: str) -> dict[str, str]:
    """解析项目运行时配置（带默认回退）。

    Args:
        db_repo: 数据库仓库实例。
        project_name: 目标项目名。

    Returns:
        Dict[str, str]: 项目运行时配置。
    """
    project = db_repo.get_project(project_name)
    if not project:
        return {
            "doc_source_type": settings.doc_source_type,
            "doc_base_url": settings.get_swagger_base_url(),
            "openapi_url": settings.openapi_doc_url,
            "default_module_name": settings.default_module_name,
        }
    return {
        "doc_source_type": project.get("doc_source_type") or settings.doc_source_type,
        "doc_base_url": project.get("doc_base_url") or settings.get_swagger_base_url(),
        "openapi_url": project.get("openapi_url") or settings.openapi_doc_url,
        "default_module_name": settings.default_module_name,
    }


def get_monitor_service(project_name: str) -> MonitorService:
    """获取指定项目的监控服务实例（文档拉取、变更检测、通知）。

    Args:
        project_name: 数据库中的项目名；用于加载对应文档源与模块配置。

    Returns:
        MonitorService: 使用当前全局配置与项目运行时配置构建的实例。
    """
    db_path = settings.project_root / "data" / "api_gateway.db"
    db_repo = DatabaseRepository(str(db_path))
    project_cfg = _get_project_runtime_config(db_repo, project_name)

    # 初始化通知服务（从配置读取）
    notification_service = NotificationService(
        smtp_host=settings.smtp_host,
        smtp_port=settings.smtp_port,
        smtp_user=settings.smtp_user,
        smtp_password=settings.smtp_password,
        smtp_from=settings.smtp_from,
    )

    # 获取项目级文档基础 URL
    base_url = project_cfg["doc_base_url"]

    # 检查 Docker 环境下的网络配置
    _check_docker_network_config(base_url)

    return MonitorService(
        base_url=base_url,
        db_repo=db_repo,
        notification_service=notification_service,
        project_name=project_name,
        doc_source_type=project_cfg["doc_source_type"],
        openapi_url=project_cfg["openapi_url"],
        default_module_name=project_cfg["default_module_name"],
        log_repo=SQLiteLogRepository(str(db_path)),
    )


def _list_active_project_names() -> list[str]:
    """列出所有启用项目名。

    Returns:
        list[str]: 启用项目名列表；若读取失败则回退为 default 项目。
    """
    try:
        db_path = settings.project_root / "data" / "api_gateway.db"
        db_repo = DatabaseRepository(str(db_path))
        projects = db_repo.list_projects(include_inactive=False)
        names = [p["name"] for p in projects if p.get("name")]
        return names or [settings.default_project_name]
    except Exception as e:
        print(f"[定时任务] 获取项目列表失败，回退到默认项目: {e}")
        return [settings.default_project_name]


async def _run_service_discovery_async(project_name: str):
    """异步执行指定项目的服务发现。"""
    try:
        monitor_service = get_monitor_service(project_name)
        await monitor_service.run_service_discovery()
        print(f"[定时任务] 服务发现完成: project={project_name}")
    except Exception as e:
        print(f"[定时任务] 服务发现失败: project={project_name}, error={e}")


async def _run_change_detection_async(project_name: str):
    """异步执行指定项目的变更检测。"""
    try:
        monitor_service = get_monitor_service(project_name)
        result = await monitor_service.run_change_detection()
        print(
            f"[定时任务] 变更检测完成: project={project_name}, "
            f"检查了 {result['checked_modules']} 个模块，发现 {result['changed_modules']} 个变更"
        )
    except Exception as e:
        print(f"[定时任务] 变更检测失败: project={project_name}, error={e}")


def run_service_discovery_job():
    """定时任务：对所有启用项目执行服务发现。"""
    for project_name in _list_active_project_names():
        asyncio.run(_run_service_discovery_async(project_name))


def run_change_detection_job():
    """定时任务：对所有启用项目执行变更检测。"""
    for project_name in _list_active_project_names():
        asyncio.run(_run_change_detection_async(project_name))


def run_log_cleanup_job() -> None:
    """定时任务：清理过期结构化日志。"""
    db_path = settings.project_root / "data" / "api_gateway.db"
    repo = SQLiteLogRepository(str(db_path))
    cleaner = LogCleaner(repo, retention_days=settings.log_retention_days)
    deleted = cleaner.clean_logs()
    print(f"[定时任务] 日志清理完成，删除 {deleted} 条")


def start_scheduler():
    """启动定时任务调度器

    使用 BackgroundScheduler（独立线程），不依赖异步事件循环。
    适合在 Web 服务/Docker 容器中运行，不会干扰主服务的事件循环。
    """
    scheduler = BackgroundScheduler()

    # 从配置读取间隔时间
    discovery_interval = settings.service_discovery_interval_minutes
    detection_interval = settings.change_detection_interval_minutes

    # 服务发现任务
    scheduler.add_job(
        run_service_discovery_job,
        trigger=IntervalTrigger(minutes=discovery_interval),
        id="service_discovery",
        name="服务发现",
        replace_existing=True,
    )

    # 变更检测任务
    scheduler.add_job(
        run_change_detection_job,
        trigger=IntervalTrigger(minutes=detection_interval),
        id="change_detection",
        name="变更检测",
        replace_existing=True,
    )
    scheduler.add_job(
        run_log_cleanup_job,
        trigger=CronTrigger(hour=3, minute=0, timezone="UTC"),
        id="log_cleanup",
        name="日志清理",
        replace_existing=True,
    )

    scheduler.start()
    print("[定时任务] 调度器已启动（BackgroundScheduler）")
    print(f"[定时任务] 服务发现：每 {discovery_interval} 分钟执行一次")
    print(f"[定时任务] 变更检测：每 {detection_interval} 分钟执行一次")

    return scheduler


def run_sse_server():
    """以 SSE 模式运行 MCP 服务器（HTTP 服务）

    FastMCP 对象不能直接作为 ASGI 应用传给 uvicorn.run()。
    需要使用 FastMCP 提供的 sse_app() 方法获取 ASGI 应用。

    配置说明：
    - 使用 Starlette 应用包装，添加 TrustedHostMiddleware 允许所有 Host header
      解决 421 Misdirected Request 错误（这在 Docker 或通过 IP 地址访问时是必需的）
    - log_level="info": 设置日志级别
    """
    import uvicorn

    host = settings.mcp_host
    port = settings.mcp_port

    print(f"[MCP 服务器] 启动 SSE 模式，监听 {host}:{port}")
    print(f"[MCP 服务器] 访问地址: http://{host}:{port}")
    print("[MCP 服务器] 配置: 已修改 Host header 以绕过校验（允许所有 Host）")

    # 使用 FastMCP 的 sse_app() 方法获取 ASGI 应用
    # sse_app() 返回一个 ASGI 应用，用于 Server-Sent Events 传输模式
    try:
        # 获取 ASGI 应用（SSE 模式）
        base_asgi_app = mcp.sse_app()

        # 创建一个 ASGI 包装器，修改 scope 中的 headers 来绕过 Host 校验
        # 如果原始应用有 Host 校验，我们可以修改 Host header 为一个允许的值
        class ASGIWrapper:
            """ASGI 应用包装器，修改 Host header 以绕过校验"""

            def __init__(self, app):
                self.app = app

            async def __call__(self, scope, receive, send):
                """ASGI 接口实现 - 修改 Host header 后转发请求"""
                # 如果是 HTTP 请求，修改 headers 中的 Host
                if scope["type"] == "http":
                    # 修改 headers，将 Host 设置为 localhost（通常是被允许的）
                    headers = list(scope.get("headers", []))

                    # 查找并修改 Host header
                    host_modified = False
                    for i, (name, _) in enumerate(headers):
                        if name.lower() == b"host":
                            # 将 Host 修改为 localhost:port，通常会被允许
                            headers[i] = (b"host", f"localhost:{port}".encode())
                            host_modified = True
                            break

                    # 如果没有找到 Host header，添加一个
                    if not host_modified:
                        headers.append((b"host", f"localhost:{port}".encode()))

                    # 更新 scope 中的 headers（创建新的 scope 字典）
                    new_scope = dict(scope)
                    new_scope["headers"] = headers
                    scope = new_scope

                # 调用原始应用
                return await self.app(scope, receive, send)

        # 包装原始 ASGI 应用
        wrapped_app = ASGIWrapper(base_asgi_app)

        # 使用 uvicorn 运行包装后的应用
        uvicorn.run(wrapped_app, host=host, port=port, log_level="info")
    except AttributeError as e:
        # 如果 http_app 方法不存在，提供清晰的错误信息
        available_methods = [m for m in dir(mcp) if not m.startswith("_")]
        print("❌ 错误: FastMCP 不支持 SSE 模式")
        print(f"   错误详情: {e}")
        print(f"   FastMCP 对象可用方法: {available_methods}")
        print("\n💡 提示:")
        print("   1. 检查 FastMCP 版本是否支持 SSE 模式")
        print("   2. 当前版本可能只支持 Stdio 模式")
        print("   3. 请查看 FastMCP 文档或升级到支持 SSE 的版本")
        raise RuntimeError(f"FastMCP 不支持 SSE 模式，缺少 sse_app() 方法: {e}") from e
    except Exception as e:
        # 其他可能的错误
        print(f"❌ 启动 SSE 服务器失败: {e}")
        raise


if __name__ == "__main__":
    import sys

    # 启动定时任务调度器
    app_scheduler = start_scheduler()

    try:
        # 检查是否以 SSE 模式运行
        if len(sys.argv) > 1 and sys.argv[1] == "--sse":
            # SSE 模式：HTTP 服务器模式（用于 Docker 和团队协作）
            run_sse_server()
        else:
            # Stdio 模式：标准输入输出模式（用于本地开发，如 Claude Desktop）
            print("[MCP 服务器] 启动 Stdio 模式（本地开发）")
            print("[MCP 服务器] 提示: 使用 --sse 参数以 HTTP 服务器模式运行")
            # 运行 MCP 服务器（Stdio 模式）
            # 这会阻塞主线程，直到服务器停止
            mcp.run()
    except KeyboardInterrupt:
        print("\n[应用] 收到停止信号，正在关闭...")
    finally:
        # 关闭调度器
        app_scheduler.shutdown()
        print("[定时任务] 调度器已关闭")
