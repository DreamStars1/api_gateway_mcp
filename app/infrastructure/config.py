"""环境变量配置模块

本模块负责管理应用的所有配置项，支持从环境变量和 .env 文件加载配置。
使用 pydantic-settings 实现类型安全的配置管理。
"""
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional


class Settings(BaseSettings):
    """应用配置类
    
    使用 pydantic-settings 管理所有配置项，支持从环境变量和 .env 文件加载。
    所有配置项都有合理的默认值，适合本地开发环境使用。
    
    Attributes:
        api_base_url (str): API 目标地址，默认 "http://localhost:8080"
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
    """
    
    # API 目标地址
    api_base_url: str = "http://localhost:8080"
    
    # API 认证 Token (可选，用于自动注入)
    api_auth_token: Optional[str] = None
    
    # API 认证 Header 名称 (默认 Authorization)
    api_auth_header: str = "Authorization"
    
    # API 认证 Token 前缀 (如 Bearer)
    api_auth_prefix: str = "Bearer"
    
    # 限流配置（开发环境设置较大值）
    rate_limit_max: int = 100  # 令牌桶容量
    rate_limit_per_second: float = 50.0  # 每秒补充速率
    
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
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )


# 全局单例配置
settings = Settings()
