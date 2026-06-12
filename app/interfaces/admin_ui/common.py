"""管理端共享辅助（数据库路径、项目运行时配置等）。"""

from __future__ import annotations

import re

from app.infrastructure.adapters.database_repo import DatabaseRepository
from app.infrastructure.config import settings


def get_database_path() -> str:
    """返回默认 SQLite 数据库文件路径（项目根下 ``data/api_gateway.db``）。

    Returns:
        绝对路径字符串。
    """
    return str(settings.project_root / "data" / "api_gateway.db")


def validate_email(email: str) -> tuple[bool, str | None]:
    """校验邮箱格式。

    Args:
        email: 待校验字符串。

    Returns:
        ``(是否通过, 失败原因)``；通过时第二项为 ``None``。
    """
    if not email or not email.strip():
        return (False, "邮箱不能为空")

    email_pattern = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
    if not email_pattern.match(email.strip()):
        return (False, "邮箱格式不正确")

    return (True, None)


def validate_webhook_url(url: str) -> tuple[bool, str | None]:
    """校验飞书 Webhook URL 前缀。

    Args:
        url: 待校验 URL。

    Returns:
        ``(是否通过, 失败原因)``。
    """
    if not url or not url.strip():
        return (False, "Webhook URL 不能为空")

    url = url.strip()
    if not url.startswith("https://open.feishu.cn/open-apis/bot/v2/hook/"):
        return (
            False,
            "飞书 Webhook URL 格式不正确，应以 https://open.feishu.cn/open-apis/bot/v2/hook/ 开头",
        )

    return (True, None)


def validate_notification_address(notification_type: str, address: str) -> tuple[bool, str | None]:
    """按通知方式统一校验地址。

    Args:
        notification_type: ``email`` 或 ``feishu``。
        address: 邮箱或 Webhook URL。

    Returns:
        ``(是否通过, 失败原因)``。
    """
    if notification_type == "email":
        return validate_email(address)
    if notification_type == "feishu":
        return validate_webhook_url(address)
    return (False, "未知的通知方式")


def get_project_runtime_config(db_repo: DatabaseRepository, project_name: str) -> dict[str, str]:
    """读取项目文档源相关配置；库中无项目记录时回退到全局 ``settings``。

    Args:
        db_repo: 数据仓库。
        project_name: 项目名。

    Returns:
        含 ``doc_source_type``、``doc_base_url``、``openapi_url``、``default_module_name`` 的字典。
    """
    project = db_repo.get_project(project_name)
    if not project:
        return {
            "doc_source_type": settings.doc_source_type,
            "doc_base_url": settings.get_swagger_base_url(),
            "openapi_url": settings.openapi_doc_url,
            "default_module_name": settings.default_module_name,
        }
    dm = project.get("default_module_name")
    default_mod = (str(dm).strip() if dm else "") or settings.default_module_name
    return {
        "doc_source_type": project.get("doc_source_type") or settings.doc_source_type,
        "doc_base_url": project.get("doc_base_url") or settings.get_swagger_base_url(),
        "openapi_url": project.get("openapi_url") or settings.openapi_doc_url,
        "default_module_name": default_mod,
    }
