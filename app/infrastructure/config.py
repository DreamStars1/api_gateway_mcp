"""环境变量配置模块

本模块负责管理应用的所有配置项，支持从环境变量和 .env 文件加载配置。
使用 pydantic-settings 实现类型安全的配置管理。
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """应用配置类

    使用 pydantic-settings 管理所有配置项，支持从环境变量和 .env 文件加载。
    所有配置项都有合理的默认值，适合本地开发环境使用。

    Attributes:
        project_root (Path): 项目根目录路径（自动计算，不可配置）
        api_base_url (str): API 目标地址，默认 "http://localhost:8081"
        swagger_base_url (str): Swagger 服务基础 URL，默认与 api_base_url 相同
        api_auth_token (Optional[str]): API 认证 Token，用于自动注入到请求头
        api_auth_header (str): 认证 Header 名称，默认 "Authorization"
        api_auth_prefix (str): Token 前缀，默认 "Bearer"
        rate_limit_max (int): 令牌桶容量，默认 100（开发环境大值）
        rate_limit_per_second (float): 每秒补充速率，默认 50.0（开发环境大值）
        swagger_doc_path (str): Swagger 文档路径，默认 "data/api_docs.json"
        http_connect_timeout (int): HTTP 连接超时（秒），默认 10
        http_read_timeout (int): HTTP 读取超时（秒），默认 30
        max_response_size (int): 最大响应大小（字节），默认 50000（50KB）
        log_level (str): 日志级别，默认 "DEBUG"
        log_format (str): 日志格式，默认 "text"（可选 "text" 或 "json"）
        mcp_server_name (str): MCP 服务器名称，默认 "openapi-gateway"
        mcp_server_version (str): MCP 服务器版本，默认 "1.0.0"

    Note:
        配置加载优先级：
        1. 环境变量（最高优先级）
        2. .env 文件
        3. 默认值（最低优先级）

        project_root 是自动计算的路径，不从环境变量读取。
    """

    # API 目标地址
    api_base_url: str = "http://localhost:8081"

    # Swagger 服务基础 URL（用于服务发现和透视镜功能）
    swagger_base_url: str | None = None

    # 文档来源配置（策略模式）
    default_project_name: str = "default"
    doc_source_type: str = "swagger_resources"  # swagger_resources | openapi_json
    openapi_doc_url: str = ""  # doc_source_type=openapi_json 时使用
    default_module_name: str = "default"  # openapi_json 模式默认模块名

    # API 认证 Token (可选，用于自动注入)
    api_auth_token: str | None = None

    # API 认证 Header 名称 (默认 Authorization)
    api_auth_header: str = "Authorization"

    # API 认证 Token 前缀 (如 Bearer)
    api_auth_prefix: str = "Bearer"

    # 限流配置（开发环境设置较小值）
    rate_limit_max: int = 50  # 令牌桶容量
    rate_limit_per_second: float = 20.0  # 每秒补充速率

    # Swagger 文档路径
    swagger_doc_path: str = "data/api_docs.json"

    # HTTP 超时配置
    http_connect_timeout: int = 10  # 连接超时（秒）
    http_read_timeout: int = 30  # 读取超时（秒）

    # 响应大小限制（字节）
    max_response_size: int = 50000  # 50KB

    # 日志配置
    log_level: str = "DEBUG"  # 日志级别
    log_format: str = "text"  # 日志格式（text/json）

    # MCP 服务器配置
    mcp_server_name: str = "openapi-gateway"
    mcp_server_version: str = "1.0.0"
    mcp_host: str = "0.0.0.0"  # SSE 模式监听地址
    mcp_port: int = 8000  # SSE 模式监听端口

    # 定时任务配置
    service_discovery_interval_minutes: int = 15  # 服务发现间隔（分钟）
    change_detection_interval_minutes: int = 15  # 变更检测间隔（分钟）
    log_retention_days: int = 7  # 结构化日志保留天数

    # 邮件通知配置（可选）
    smtp_host: str = "localhost"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""

    # 邮件发送限流配置
    email_rate_limit_max: int = 10  # 邮件发送限流：令牌桶容量（每小时最多发送数量）
    email_rate_limit_per_hour: float = 10.0  # 每小时补充速率

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        # 确保环境变量优先于 .env 文件
        env_prefix="",
        env_ignore_empty=True,
    )

    @property
    def project_root(self) -> Path:
        """项目根目录路径

        自动计算项目根目录，基于 config.py 文件位置向上查找。
        返回 Path 对象，指向项目根目录。

        Returns:
            Path: 项目根目录路径
        """
        # config.py 位于 app/infrastructure/，向上两级到项目根目录
        return Path(__file__).parent.parent.parent

    def get_swagger_base_url(self) -> str:
        """获取 Swagger 服务基础 URL

        如果 swagger_base_url 未设置，则使用 api_base_url 作为默认值。

        Returns:
            str: Swagger 服务基础 URL
        """
        return self.swagger_base_url if self.swagger_base_url else self.api_base_url


# 全局单例配置
settings = Settings()
