"""定时任务管理页面

提供定时任务的主动触发和测试功能。
"""

import asyncio
from typing import Any, cast

import streamlit as st

from app.application.change_log_notification_digest import (
    DiffPathDigest,
    build_manual_email_subject_body,
    build_manual_feishu_text,
    parse_diff_path_digest,
)
from app.application.services.monitor_service import MonitorService
from app.application.use_cases.build_notification_payload import BuildNotificationPayloadUseCase
from app.application.use_cases.compare_snapshots import CompareSnapshotsUseCase
from app.application.use_cases.peek_module_apis import PeekModuleApisUseCase
from app.application.utils.datetime_display import (
    format_beijing_iso_space,
    format_beijing_mmdd_hhmm,
)
from app.infrastructure.adapters.database_repo import DatabaseRepository
from app.infrastructure.adapters.log_repo import SQLiteLogRepository
from app.infrastructure.adapters.notification_service import NotificationService
from app.infrastructure.config import settings
from app.interfaces.admin_ui.common import get_database_path, get_project_runtime_config


async def _enrich_digest_methods_from_latest_api(
    digest: DiffPathDigest, module_name: str, project_name: str, db_repo: DatabaseRepository
) -> DiffPathDigest:
    """基于最新接口定义回填历史 diff 摘要中缺失的 HTTP 方法。

    说明：
        历史 ``diff_content`` 可能只包含 ``~ /path``，没有 ``METHOD``。该回填仅在
        方法缺失时生效，避免影响已携带方法的新日志内容。
    """
    if not digest.added_paths and not digest.modified_paths:
        return digest

    missing_added = [path for path in digest.added_paths if not digest.added_methods.get(path)]
    missing_modified = [path for path in digest.modified_paths if not digest.modified_methods.get(path)]
    if not missing_added and not missing_modified:
        return digest

    try:
        project_cfg = get_project_runtime_config(db_repo, project_name)
        peek_uc = PeekModuleApisUseCase(
            base_url=project_cfg["doc_base_url"],
            project_name=project_name,
            doc_source_type=project_cfg["doc_source_type"],
            openapi_url=project_cfg["openapi_url"],
            default_module_name=project_cfg["default_module_name"],
        )
        api_list = await peek_uc.execute(module_name, cleaned=True)
    except Exception:
        return digest

    methods_by_path: dict[str, set[str]] = {}
    for api in api_list:
        api_path = str(api.get("path", "") or "").strip()
        method = str(api.get("method", "") or "").strip().upper()
        if not api_path or not method:
            continue
        methods_by_path.setdefault(api_path, set()).add(method)

    def _pick_method(path: str) -> str:
        candidates = sorted(methods_by_path.get(path, set()))
        return candidates[0] if candidates else ""

    added_methods = dict(digest.added_methods)
    modified_methods = dict(digest.modified_methods)
    changed = False

    for path in missing_added:
        method = _pick_method(path)
        if method:
            added_methods[path] = method
            changed = True
    for path in missing_modified:
        method = _pick_method(path)
        if method:
            modified_methods[path] = method
            changed = True

    if not changed:
        return digest

    rebuilt_lines: list[str] = []
    for path in sorted(digest.added_paths):
        method = added_methods.get(path, "")
        method_prefix = f"{method} " if method else ""
        rebuilt_lines.append(f"  ✅ 新增: {method_prefix}{path}")
    for path in sorted(digest.modified_paths):
        method = modified_methods.get(path, "")
        method_prefix = f"{method} " if method else ""
        rebuilt_lines.append(f"  🔄 修改: {method_prefix}{path}")
        summary = digest.modified_summaries.get(path, "（历史变更日志未包含具体 diff）")
        rebuilt_lines.append(f"    变更详情: {summary}")

    return DiffPathDigest(
        added_paths=digest.added_paths,
        modified_paths=digest.modified_paths,
        added_methods=added_methods,
        modified_methods=modified_methods,
        modified_summaries=dict(digest.modified_summaries),
        api_list_lines=tuple(rebuilt_lines),
        added_count=digest.added_count,
        modified_count=digest.modified_count,
    )


def get_monitor_service(project_name: str) -> MonitorService:
    """获取监控服务实例。

    Args:
        project_name: 项目名。

    Returns:
        MonitorService: 绑定指定项目配置的监控服务实例。
    """
    db_path = get_database_path()
    db_repo = DatabaseRepository(db_path=db_path)
    project_cfg = get_project_runtime_config(db_repo, project_name)

    # 初始化通知服务（从配置读取）
    notification_service = NotificationService(
        smtp_host=settings.smtp_host,
        smtp_port=settings.smtp_port,
        smtp_user=settings.smtp_user,
        smtp_password=settings.smtp_password,
        smtp_from=settings.smtp_from,
    )

    return MonitorService(
        base_url=project_cfg["doc_base_url"],
        db_repo=db_repo,
        notification_service=notification_service,
        project_name=project_name,
        doc_source_type=project_cfg["doc_source_type"],
        openapi_url=project_cfg["openapi_url"],
        default_module_name=project_cfg["default_module_name"],
        log_repo=SQLiteLogRepository(db_path=db_path),
    )


async def run_service_discovery_async(
    project_name: str, auto_detect_changes: bool = True
) -> dict[str, Any]:
    """异步执行服务发现

    Args:
        project_name: 项目名。
        auto_detect_changes: 是否在服务发现后自动执行变更检测，默认 True（与定时任务行为一致）

    Returns:
        Dict[str, Any]: 执行结果，包含 ``success``、``message`` 和可选 ``data`` 字段。
    """
    try:
        monitor_service = get_monitor_service(project_name)
        result = await monitor_service.run_service_discovery(
            auto_detect_changes=auto_detect_changes
        )

        message = "✅ 服务发现完成"
        if auto_detect_changes and "change_detection" in result:
            cd_data = result["change_detection"]
            message += f"，检查了 {cd_data.get('checked_modules', 0)} 个模块，发现 {cd_data.get('changed_modules', 0)} 个变更"

        return {"success": True, "message": message, "data": result}
    except Exception as e:
        return {"success": False, "message": f"❌ 服务发现失败: {str(e)}"}


async def run_change_detection_async(project_name: str) -> dict[str, Any]:
    """异步执行变更检测。

    Args:
        project_name: 项目名。

    Returns:
        Dict[str, Any]: 执行结果，包含 ``success``、``message`` 和可选 ``data`` 字段。
    """
    try:
        monitor_service = get_monitor_service(project_name)
        result = await monitor_service.run_change_detection()
        return {
            "success": True,
            "message": f"✅ 变更检测完成: 检查了 {result['checked_modules']} 个模块，发现 {result['changed_modules']} 个变更",
            "data": result,
        }
    except Exception as e:
        return {"success": False, "message": f"❌ 变更检测失败: {str(e)}"}


async def run_full_check_async(project_name: str) -> dict[str, Any]:
    """异步执行完整检查（服务发现 + 变更检测）。

    Args:
        project_name: 项目名。

    Returns:
        Dict[str, Any]: 执行结果，包含 ``success``、``message`` 和可选 ``data`` 字段。
    """
    try:
        monitor_service = get_monitor_service(project_name)
        result = await monitor_service.run_full_check()
        return {"success": True, "message": "✅ 完整检查完成", "data": result}
    except Exception as e:
        return {"success": False, "message": f"❌ 完整检查失败: {str(e)}"}


async def test_single_module_async(module_name: str, project_name: str) -> dict[str, Any]:
    """测试单个模块的变更检测。

    Args:
        module_name: 模块名。
        project_name: 项目名。

    Returns:
        Dict[str, Any]: 执行结果，包含 ``success``、``message`` 与 ``has_changes`` 字段。
    """
    try:
        monitor_service = get_monitor_service(project_name)
        has_changes = await monitor_service.check_module_changes(module_name)
        return {
            "success": True,
            "message": f"✅ 模块 {module_name} 检查完成",
            "has_changes": has_changes,
        }
    except Exception as e:
        return {"success": False, "message": f"❌ 模块 {module_name} 检查失败: {str(e)}"}


async def send_change_log_notification_async(
    module_name: str,
    diff_content: str,
    created_at: str,
    project_name: str,
    change_log_id: int = 0,
    source: str = "manual_snapshot_compare",
    change_report_json: str | None = None,
) -> dict[str, Any]:
    """手动发送变更日志通知给订阅者

    Args:
        module_name: 模块名
        diff_content: 变更日志内容（文本格式）
        created_at: 变更时间（展示用字符串，建议为北京时间，如 ``format_beijing_iso_space``）
        project_name: 项目名。
        change_log_id: 变更日志 ID（可选）。
        source: 变更来源（默认手动比较）。
        change_report_json: 结构化变更 JSON（优先使用，可选）。

    Returns:
        Dict[str, Any]: 发送结果
    """
    try:
        monitor_service = get_monitor_service(project_name)
        db_repo = DatabaseRepository(db_path=get_database_path())

        # 获取订阅者
        subscribers = db_repo.get_subscribers(module_name, project_name=project_name)

        if not subscribers:
            return {"success": False, "message": f"模块 {module_name} 没有活跃的订阅者"}

        # 构建通知内容
        notification_service = monitor_service.notification_service
        payload_builder = BuildNotificationPayloadUseCase()
        # 优先走结构化日志链路，避免继续依赖文本反解析
        unified_payload = None
        if change_report_json:
            unified_payload = payload_builder.execute(
                project_name=project_name,
                module_name=module_name,
                change_log_id=change_log_id,
                source=source,
                created_at=created_at,
                change_report_json=change_report_json,
            )
        else:
            # 兼容旧日志：仅在无结构化字段时退回文本解析链路
            path_digest = parse_diff_path_digest(diff_content)
            path_digest = await _enrich_digest_methods_from_latest_api(
                path_digest, module_name, project_name, db_repo
            )
            diff_lines = diff_content.split("\n")

        # 打印订阅者信息
        print(f"[手动通知] 模块: {module_name}")
        print(f"[手动通知] 订阅者数量: {len(subscribers)}")
        for idx, sub in enumerate(subscribers, 1):
            print(
                f"[手动通知] 订阅者 #{idx}: {sub.get('subscriber_name', 'unknown')} ({sub.get('notification_type', 'unknown')}) -> {sub.get('notification_address', 'unknown')}"
            )

        # 打印通知服务配置
        print("[手动通知] 通知服务配置:")
        print(f"  - SMTP Host: {notification_service.smtp_host}")
        print(f"  - SMTP Port: {notification_service.smtp_port}")
        print(
            f"  - SMTP User: {notification_service.smtp_user if notification_service.smtp_user else '(未配置)'}"
        )
        print(
            f"  - SMTP Password: {'已配置' if notification_service.smtp_password else '(未配置)'}"
        )
        print(
            f"  - SMTP From: {notification_service.smtp_from if notification_service.smtp_from else '(未配置)'}"
        )

        # 发送通知（使用文本内容）
        sent_count = 0
        failed_count = 0
        error_details = []

        # 添加发送间隔，避免频率限制（QQ 邮箱可能有发送频率限制）
        send_interval = 2.0  # 每个订阅者之间间隔 2 秒

        for idx, subscriber in enumerate(subscribers, 1):
            # 在发送多个订阅者时，添加间隔避免频率限制
            if idx > 1:
                print(f"[手动通知] 等待 {send_interval} 秒后发送下一个订阅者（避免频率限制）...")
                await asyncio.sleep(send_interval)
            try:
                notification_type = subscriber["notification_type"]
                notification_address = subscriber["notification_address"]
                subscriber_name = subscriber.get("subscriber_name", "unknown")

                print(f"[手动通知] 正在发送给 {subscriber_name} ({notification_type})...")

                if notification_type == "email":
                    if unified_payload is not None:
                        email_content = notification_service.format_payload_for_email(unified_payload)
                        subject = email_content["subject"]
                        body = email_content["body"]
                    else:
                        subject, body = build_manual_email_subject_body(
                            path_digest, module_name, project_name, diff_lines
                        )

                    success = await notification_service.send_email(
                        to=notification_address, subject=subject, body=body
                    )
                    if success:
                        sent_count += 1
                        print(f"[手动通知] ✅ 邮件发送成功给 {subscriber_name}")
                    else:
                        failed_count += 1
                        error_msg = "邮件发送失败（请查看上方日志了解详情）"
                        error_details.append(
                            f"{subscriber_name} ({notification_type}): {error_msg}"
                        )
                        print(f"[手动通知] ❌ 邮件发送失败给 {subscriber_name}")

                elif notification_type == "feishu":
                    if unified_payload is not None:
                        feishu_payload = notification_service.format_payload_for_feishu(unified_payload)
                    else:
                        full_text = build_manual_feishu_text(
                            path_digest, module_name, project_name, created_at, diff_lines
                        )
                        feishu_payload = {
                            "msg_type": "text",
                            "content": {"text": full_text},
                        }

                    success = await notification_service.send_feishu_webhook(
                        webhook_url=notification_address, content=cast(dict[str, Any], feishu_payload)
                    )
                    if success:
                        sent_count += 1
                        print(f"[手动通知] ✅ 飞书通知发送成功给 {subscriber_name}")
                    else:
                        failed_count += 1
                        error_msg = "飞书通知发送失败（请查看上方日志了解详情）"
                        error_details.append(
                            f"{subscriber_name} ({notification_type}): {error_msg}"
                        )
                        print(f"[手动通知] ❌ 飞书通知发送失败给 {subscriber_name}")
                else:
                    failed_count += 1
                    error_msg = f"未知的通知类型: {notification_type}"
                    error_details.append(f"{subscriber_name} ({notification_type}): {error_msg}")
                    print(f"[手动通知] ❌ 未知的通知类型: {notification_type}")

            except Exception as e:
                failed_count += 1
                error_msg = f"{type(e).__name__}: {str(e)}"
                error_details.append(
                    f"{subscriber.get('subscriber_name', 'unknown')} ({subscriber.get('notification_type', 'unknown')}): {error_msg}"
                )
                print(
                    f"[手动通知] ❌ 发送给 {subscriber.get('subscriber_name', 'unknown')} 失败: {e}"
                )
                import traceback

                traceback.print_exc()

        if sent_count > 0:
            message = f"✅ 成功发送给 {sent_count} 个订阅者"
            if failed_count > 0:
                message += f"，{failed_count} 个失败"
                if error_details:
                    message += "\n\n失败详情:\n" + "\n".join(
                        f"  - {detail}" for detail in error_details
                    )
            return {"success": True, "message": message}
        else:
            message = f"❌ 发送失败，所有 {len(subscribers)} 个订阅者都发送失败"
            if error_details:
                message += "\n\n失败详情:\n" + "\n".join(
                    f"  - {detail}" for detail in error_details
                )
            return {"success": False, "message": message}

    except Exception as e:
        return {"success": False, "message": f"❌ 发送通知失败: {str(e)}"}


async def push_full_api_notification_async(module_name: str, project_name: str) -> dict[str, Any]:
    """推送指定模块的完整接口列表给订阅者。

    Args:
        module_name: 模块名。
        project_name: 项目名。

    Returns:
        Dict[str, Any]: 推送结果，包含成功状态与消息。
    """
    try:
        db_repo = DatabaseRepository(db_path=get_database_path())
        subscribers = db_repo.get_subscribers(module_name, project_name=project_name)
        if not subscribers:
            return {
                "success": False,
                "message": f"模块 {module_name} 没有活跃的订阅者",
            }

        project_cfg = get_project_runtime_config(db_repo, project_name)
        peek_uc = PeekModuleApisUseCase(
            base_url=project_cfg["doc_base_url"],
            project_name=project_name,
            doc_source_type=project_cfg["doc_source_type"],
            openapi_url=project_cfg["openapi_url"],
            default_module_name=project_cfg["default_module_name"],
        )
        api_list = await peek_uc.execute(module_name, cleaned=True)
        if not api_list:
            return {
                "success": False,
                "message": f"模块 {module_name} 未获取到可推送的接口",
            }

        monitor_service = get_monitor_service(project_name)
        notification_service = monitor_service.notification_service

        def _schema_type(schema: dict[str, Any]) -> str:
            """提取 schema 的可读类型信息。"""
            if not isinstance(schema, dict):
                return "-"
            if schema.get("type"):
                return str(schema["type"])
            if isinstance(schema.get("anyOf"), list):
                types = [
                    str(item.get("type", "")) for item in schema["anyOf"] if isinstance(item, dict)
                ]
                types = [t for t in types if t]
                return " | ".join(types) if types else "anyOf"
            if isinstance(schema.get("oneOf"), list):
                return "oneOf"
            if isinstance(schema.get("allOf"), list):
                return "allOf"
            return "-"

        def _render_parameters(parameters: list[dict[str, Any]]) -> list[str]:
            """渲染参数列表为可读文本。"""
            if not parameters:
                return ["  - 无"]
            lines: list[str] = []
            for param in parameters:
                schema = param.get("schema", {}) if isinstance(param.get("schema"), dict) else {}
                required = "必填" if param.get("required") else "可选"
                param_name = param.get("name", "-")
                param_in = param.get("in", "-")
                param_type = _schema_type(schema)
                title = schema.get("title", "")
                desc = param.get("description") or schema.get("description") or ""
                extra = []
                if title:
                    extra.append(f"title={title}")
                if desc:
                    extra.append(f"desc={desc}")
                extra_text = f" ({'; '.join(extra)})" if extra else ""
                lines.append(
                    f"  - {param_name} [{param_in}] {required}, type={param_type}{extra_text}"
                )
            return lines

        def _render_request_body(request_body: dict[str, Any]) -> list[str]:
            """渲染请求体为可读文本。"""
            if not request_body:
                return ["  - 无"]
            lines: list[str] = []
            required = request_body.get("required")
            if isinstance(required, bool):
                lines.append(f"  - required: {required}")
            content = request_body.get("content", {})
            if not isinstance(content, dict) or not content:
                return lines or ["  - 无具体 content 定义"]
            for content_type, content_def in content.items():
                lines.append(f"  - content-type: {content_type}")
                schema = content_def.get("schema", {}) if isinstance(content_def, dict) else {}
                if isinstance(schema, dict):
                    s_type = _schema_type(schema)
                    lines.append(f"    - schema.type: {s_type}")
                    properties = schema.get("properties", {})
                    if isinstance(properties, dict) and properties:
                        keys = list(properties.keys())
                        preview = ", ".join(keys[:8])
                        if len(keys) > 8:
                            preview += f" ...(+{len(keys) - 8})"
                        lines.append(f"    - schema.properties: {preview}")
            return lines or ["  - 无"]

        def _render_responses(responses: dict[str, Any]) -> list[str]:
            """渲染响应定义为可读文本。"""
            if not responses:
                return ["  - 无"]
            lines: list[str] = []
            for status_code in sorted(responses.keys(), key=str):
                response_def = responses.get(status_code, {})
                if not isinstance(response_def, dict):
                    lines.append(f"  - {status_code}: (无详细定义)")
                    continue
                desc = response_def.get("description", "")
                content = response_def.get("content", {})
                if isinstance(content, dict) and content:
                    content_types = ", ".join(content.keys())
                    lines.append(f"  - {status_code}: {desc} [content: {content_types}]")
                else:
                    lines.append(f"  - {status_code}: {desc}")
            return lines

        api_lines: list[str] = []
        for idx, api in enumerate(api_list, start=1):
            method = api.get("method", "UNKNOWN")
            path = api.get("path", "")
            description = api.get("description") or api.get("summary") or "-"
            summary = api.get("summary", "")
            parameters = (
                api.get("parameters", []) if isinstance(api.get("parameters"), list) else []
            )
            request_body = (
                api.get("requestBody", {}) if isinstance(api.get("requestBody"), dict) else {}
            )
            responses = api.get("responses", {}) if isinstance(api.get("responses"), dict) else {}

            block_lines = [
                f"[{idx}] {method} {path}",
                f"描述: {description}",
            ]
            if summary and summary != description:
                block_lines.append(f"摘要: {summary}")
            block_lines.append("参数:")
            block_lines.extend(_render_parameters(parameters))
            block_lines.append("请求体:")
            block_lines.extend(_render_request_body(request_body))
            block_lines.append("响应:")
            block_lines.extend(_render_responses(responses))
            api_lines.append("\n".join(block_lines))

        api_text = "\n\n".join(api_lines)
        subject = f"【全量接口推送】{project_name}/{module_name} 共 {len(api_list)} 个接口"
        email_body = (
            f"项目: {project_name}\n"
            f"模块: {module_name}\n"
            f"接口总数: {len(api_list)}\n\n"
            "完整接口定义:\n"
            f"{api_text}\n"
        )
        feishu_text = (
            f"【全量接口推送】\n项目: {project_name}\n模块: {module_name}\n"
            f"接口总数: {len(api_list)}\n\n完整接口定义:\n{api_text}"
        )
        feishu_payload = {"msg_type": "text", "content": {"text": feishu_text}}

        sent_count = 0
        failed_count = 0
        for subscriber in subscribers:
            notification_type = subscriber.get("notification_type")
            notification_address = subscriber.get("notification_address")
            if not notification_address:
                failed_count += 1
                continue

            if notification_type == "email":
                ok = await notification_service.send_email(
                    to=notification_address,
                    subject=subject,
                    body=email_body,
                )
                sent_count += int(ok)
                failed_count += int(not ok)
            elif notification_type == "feishu":
                ok = await notification_service.send_feishu_webhook(
                    webhook_url=notification_address,
                    content=feishu_payload,
                )
                sent_count += int(ok)
                failed_count += int(not ok)
            else:
                failed_count += 1

        if sent_count > 0:
            return {
                "success": True,
                "message": f"✅ 全量接口已推送：成功 {sent_count}，失败 {failed_count}",
            }
        return {
            "success": False,
            "message": f"❌ 全量接口推送失败：成功 {sent_count}，失败 {failed_count}",
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"❌ 全量接口推送失败: {str(e)}",
        }


def _render_tasks_interval_expander() -> None:
    """展示定时任务间隔说明（读自环境/配置）。"""
    with st.expander("⚙️ 定时任务配置", expanded=False):
        col1, col2 = st.columns(2)
        with col1:
            discovery_interval = settings.service_discovery_interval_minutes
            st.info(f"**服务发现间隔**: {discovery_interval} 分钟")
        with col2:
            detection_interval = settings.change_detection_interval_minutes
            st.info(f"**变更检测间隔**: {detection_interval} 分钟")

        st.markdown(
            "💡 提示: 可在 `.env` 文件中修改 `SERVICE_DISCOVERY_INTERVAL_MINUTES` 和 `CHANGE_DETECTION_INTERVAL_MINUTES` 来调整间隔时间"
        )


def render_tasks_page():
    """渲染定时任务管理页面"""
    st.title("⏰ 定时任务管理")
    st.markdown("主动触发定时任务，测试服务发现和变更检测功能。")

    # 获取数据库路径
    db_path = get_database_path()

    try:
        # 初始化依赖
        db_repo = DatabaseRepository(db_path=db_path)
        from app.application.use_cases.get_all_modules import GetAllModulesUseCase

        get_all_uc = GetAllModulesUseCase(db_repo)
        projects = db_repo.list_projects(include_inactive=False)
        project_names = (
            [p["name"] for p in projects] if projects else [settings.default_project_name]
        )
        selected_project = st.selectbox(
            "当前项目",
            options=project_names,
            index=project_names.index(settings.default_project_name)
            if settings.default_project_name in project_names
            else 0,
            key="selected_project_tasks",
            help="任务执行、日志与手动通知都按项目隔离",
        )

        # 项目级操作（服务发现迁移到这里）
        with st.expander("📁 项目级操作", expanded=False):
            auto_detect = st.checkbox(
                "服务发现后自动检测变更", value=True, key="auto_detect_changes"
            )
            if st.button(
                "🔄 执行服务发现",
                type="primary",
                width="stretch",
                key="run_discovery_project_level",
            ):
                with st.spinner(f"正在执行项目 {selected_project} 的服务发现..."):
                    result = asyncio.run(
                        run_service_discovery_async(
                            selected_project, auto_detect_changes=auto_detect
                        )
                    )
                    if result["success"]:
                        st.success(result["message"])
                        if "data" in result and "change_detection" in result["data"]:
                            cd_data = result["data"]["change_detection"]
                            st.info(
                                f"检查了 {cd_data.get('checked_modules', 0)} 个模块，"
                                f"发现 {cd_data.get('changed_modules', 0)} 个变更"
                            )
                        st.rerun()
                    else:
                        st.error(result["message"])

        # 获取所有模块
        modules = get_all_uc.execute(project_name=selected_project)
        module_names = [m.name for m in modules] if modules else []

        _render_tasks_interval_expander()

        st.divider()

        # 任务操作区域
        st.markdown("### 任务操作")

        col1, col2 = st.columns(2)

        with col1:
            if st.button("🔍 执行变更检测", type="primary", use_container_width=True):
                with st.spinner("正在执行变更检测..."):
                    result = asyncio.run(run_change_detection_async(selected_project))
                    if result["success"]:
                        st.success(result["message"])
                        if "data" in result:
                            data = result["data"]
                            if "change_detection" in data:
                                cd_data = data["change_detection"]
                                st.info(
                                    f"检查了 {cd_data.get('checked_modules', 0)} 个模块，发现 {cd_data.get('changed_modules', 0)} 个变更"
                                )
                        st.rerun()
                    else:
                        st.error(result["message"])

        with col2:
            if st.button("🚀 执行完整检查", type="primary", use_container_width=True):
                with st.spinner("正在执行完整检查（服务发现 + 变更检测）..."):
                    result = asyncio.run(run_full_check_async(selected_project))
                    if result["success"]:
                        st.success(result["message"])
                        if "data" in result:
                            data = result["data"]
                            if "change_detection" in data:
                                cd_data = data["change_detection"]
                                st.info(
                                    f"检查了 {cd_data.get('checked_modules', 0)} 个模块，发现 {cd_data.get('changed_modules', 0)} 个变更"
                                )
                        st.rerun()
                    else:
                        st.error(result["message"])

        st.divider()

        # 单模块测试
        st.markdown("### 单模块测试")
        st.markdown("测试单个模块的变更检测功能。")

        if module_names:
            selected_module = st.selectbox(
                "选择要测试的模块", options=module_names, key="test_module_select"
            )

            col_test, col_push = st.columns(2)
            with col_test:
                if st.button("🧪 测试模块", type="secondary", use_container_width=True):
                    with st.spinner(f"正在测试模块 {selected_module}..."):
                        result = asyncio.run(
                            test_single_module_async(selected_module, selected_project)
                        )
                        if result["success"]:
                            if result.get("has_changes", False):
                                st.success(f"✅ {result['message']} - 检测到变更")
                            else:
                                st.info(f"ℹ️ {result['message']} - 未检测到变更")
                        else:
                            st.error(result["message"])
            with col_push:
                if st.button("📤 推送完整接口", type="secondary", use_container_width=True):
                    with st.spinner(f"正在推送模块 {selected_module} 的完整接口..."):
                        result = asyncio.run(
                            push_full_api_notification_async(selected_module, selected_project)
                        )
                        if result["success"]:
                            st.success(result["message"])
                        else:
                            st.error(result["message"])
        else:
            st.warning("⚠️ 暂无模块，请先在「模块管理」页面同步模块信息。")

        st.divider()

        # 任务状态和历史
        st.markdown("### 任务执行历史")
        st.info("💡 定时任务会在后台自动执行。手动触发的任务结果会显示在上方。")

        # 显示最近的变更日志
        if module_names:
            st.markdown("#### 最近的变更日志")
            selected_module_log = st.selectbox(
                "选择模块查看变更日志",
                options=["全部"] + module_names,
                key="change_log_module_select",
            )

            if selected_module_log == "全部":
                # 显示所有模块的变更日志数量
                log_data = []
                for module_name in module_names:
                    count = db_repo.get_change_logs_count(
                        module_name, project_name=selected_project
                    )
                    if count > 0:
                        log_data.append({"模块": module_name, "变更次数": count})

                if log_data:
                    import pandas as pd

                    df = pd.DataFrame(log_data)
                    st.dataframe(df, use_container_width=True, hide_index=True)
                else:
                    st.info("📭 暂无变更日志")
            else:
                # 快照对比（与变更日志条数无关，仅需至少两条快照历史）
                st.markdown("#### 快照对比并生成日志")
                snap_limit = db_repo.get_snapshot_history_keep(selected_project)
                history_rows = db_repo.list_snapshot_history(
                    selected_module_log, project_name=selected_project, limit=snap_limit
                )
                if len(history_rows) < 2:
                    st.caption(
                        "当前模块快照历史不足 2 条，无法对比。请先运行「变更检测」或「完整检查」以拉取文档并写入快照。"
                    )
                else:
                    by_id = {r["id"]: r for r in history_rows}
                    ids_ordered = [r["id"] for r in history_rows]

                    def _snap_label(sid: int) -> str:
                        row = by_id[sid]
                        ts = format_beijing_mmdd_hhmm(row["created_at"]) or str(row["created_at"])
                        h = (row.get("content_hash") or "")[:8]
                        return f"#{row['id']} · {ts} · {h}"

                    c_a, c_b, c_run = st.columns([2, 2, 1])
                    with c_a:
                        from_pick = st.selectbox(
                            "基准快照（旧）",
                            options=ids_ordered,
                            index=len(ids_ordered) - 1,
                            format_func=_snap_label,
                            key=f"snap_from_{selected_project}_{selected_module_log}",
                        )
                    with c_b:
                        to_pick = st.selectbox(
                            "对比快照（新）",
                            options=ids_ordered,
                            index=0,
                            format_func=_snap_label,
                            key=f"snap_to_{selected_project}_{selected_module_log}",
                        )
                    with c_run:
                        st.write("")
                        st.write("")
                        if st.button(
                            "比较并写入日志",
                            key=f"compare_snap_{selected_project}_{selected_module_log}",
                            type="primary",
                        ):
                            if from_pick == to_pick:
                                st.error("请选择两条不同的快照。")
                            else:
                                with st.spinner("正在比较并写入变更日志..."):
                                    uc = CompareSnapshotsUseCase(db_repo)
                                    out = uc.execute(
                                        project_name=selected_project,
                                        module_name=selected_module_log,
                                        from_snapshot_id=int(from_pick),
                                        to_snapshot_id=int(to_pick),
                                    )
                                if out["ok"]:
                                    st.success(out["message"])
                                    st.rerun()
                                else:
                                    st.error(out["message"])

                st.divider()

                # 显示指定模块的变更日志详情
                count = db_repo.get_change_logs_count(
                    selected_module_log, project_name=selected_project
                )
                if count > 0:
                    st.success(f"模块 {selected_module_log} 共有 {count} 条变更日志")

                    # 获取变更日志详情
                    change_logs = db_repo.get_change_logs(
                        selected_module_log, project_name=selected_project
                    )

                    # 显示变更日志列表
                    for idx, log in enumerate(change_logs, 1):
                        _log_ts = format_beijing_mmdd_hhmm(log["created_at"]) or str(
                            log["created_at"]
                        )
                        with st.expander(f"📋 变更日志 #{idx} - {_log_ts}", expanded=(idx == 1)):
                            # 显示变更详情
                            st.text_area(
                                "变更详情",
                                value=log["diff_content"],
                                height=300,
                                key=f"change_log_{log['id']}",
                                disabled=True,
                            )

                            # 手动发送通知按钮
                            if st.button("📧 发送给订阅者", key=f"send_notification_{log['id']}"):
                                with st.spinner("正在发送通知..."):
                                    result = asyncio.run(
                                        send_change_log_notification_async(
                                            selected_module_log,
                                            log["diff_content"],
                                            format_beijing_iso_space(log["created_at"])
                                            or str(log["created_at"]),
                                            selected_project,
                                            change_log_id=int(log.get("id", 0) or 0),
                                            source=str(log.get("source") or "auto_detection"),
                                            change_report_json=cast(str | None, log.get("change_report_json")),
                                        )
                                    )
                                    if result["success"]:
                                        st.success(result["message"])
                                    else:
                                        st.error(result["message"])
                else:
                    st.info(f"模块 {selected_module_log} 暂无变更日志")

    except FileNotFoundError as e:
        st.error(f"❌ 数据库文件未找到: {e}")
        st.info(f"💡 提示: 数据库路径应为 `{db_path}`")
    except Exception as e:
        st.error(f"❌ 加载失败: {e}")
        st.exception(e)
