"""模块管理页面

交互式控制台，用于管理 API 模块的服务状态。
"""

import asyncio
import json
import re
import ssl
import traceback
from typing import Any

import httpx
import pandas as pd
import streamlit as st

from app.application.use_cases.get_all_modules import GetAllModulesUseCase
from app.application.use_cases.peek_module_apis import PeekModuleApisUseCase
from app.application.use_cases.toggle_service import ToggleServiceUseCase
from app.application.utils.datetime_display import (
    format_beijing_iso_offset,
    naive_utc_to_beijing_naive,
)
from app.domain.models.module import Module
from app.infrastructure.adapters.database_repo import DatabaseRepository
from app.infrastructure.config import settings
from app.application.project_template import (
    DEFAULT_NOTIFICATION_TEMPLATE_KEY,
    DEFAULT_SNAPSHOT_HISTORY_KEEP,
)
from app.interfaces.admin_ui.common import get_database_path, get_project_runtime_config
from app.interfaces.admin_ui.tasks import get_monitor_service


def validate_url(url: str) -> tuple[bool, str | None]:
    """验证 URL 格式

    支持的主机名格式：
    - 标准域名（如 example.com）
    - localhost
    - host.docker.internal（Docker 环境访问宿主机）
    - IP 地址（如 192.168.1.1）

    Args:
        url: 待验证的 URL

    Returns:
        Tuple[bool, Optional[str]]: (是否有效, 错误消息)
    """
    if not url or not url.strip():
        return (False, "URL 不能为空")

    url = url.strip()
    url_pattern = re.compile(
        r"^https?://"
        r"(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|"
        r"localhost|"
        r"host\.docker\.internal|"
        r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})"
        r"(?::\d+)?"
        r"(?:/?|[/?]\S+)$",
        re.IGNORECASE,
    )

    if not url_pattern.match(url):
        return (
            False,
            "URL 格式不正确，应为: http://hostname:port 或 https://hostname:port\n支持的主机名: 域名、localhost、host.docker.internal、IP 地址",
        )

    return (True, None)


def _format_peek_modules_error(exc: BaseException, cfg: dict[str, str]) -> str:
    """将透视模块时的异常转换为用户可读说明（含当前文档地址上下文）。"""
    doc_type = (cfg.get("doc_source_type") or "").strip()
    if doc_type == "openapi_json":
        doc_addr = (cfg.get("openapi_url") or "").strip()
        addr_line = f"**OpenAPI 地址**：`{doc_addr}`" if doc_addr else "**OpenAPI 地址**：未配置"
    else:
        doc_addr = (cfg.get("doc_base_url") or "").strip()
        addr_line = f"**文档基础地址**：`{doc_addr}`" if doc_addr else "**文档基础地址**：未配置"

    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return (
            f"{addr_line}\n\n"
            f"服务端返回 **HTTP {code}**。请确认 URL 正确、路径存在；若需认证，请检查网关或文档服务是否在浏览器外可匿名访问。"
        )

    if isinstance(exc, httpx.ConnectTimeout):
        return (
            f"{addr_line}\n\n"
            "**连接超时**：在限定时间内无法建立 TCP 连接。请确认目标服务已启动、主机与端口正确；"
            "若在 **Docker 容器**内访问宿主机上的 API，请使用 `host.docker.internal`（或宿主机 IP），不要用 `localhost` / `127.0.0.1`。"
        )

    if isinstance(exc, httpx.ReadTimeout):
        return (
            f"{addr_line}\n\n"
            "**读取超时**：已连上服务，但长时间未收齐响应。请检查对端负载或适当增大超时配置。"
        )

    if isinstance(exc, httpx.TimeoutException):
        return (
            f"{addr_line}\n\n**请求超时**：请检查网络状况、服务是否卡顿，或目标是否过远（高延迟）。"
        )

    if isinstance(exc, httpx.ConnectError):
        ssl_hint = ""
        _walk: BaseException | None = exc
        while _walk is not None:
            if isinstance(_walk, ssl.SSLError):
                ssl_hint = (
                    "\n\n若涉及 **HTTPS**，还可能是证书不受信任（自签名等），"
                    "需在文档服务侧使用有效证书或在受信环境访问。"
                )
                break
            _walk = _walk.__cause__
        return (
            f"{addr_line}\n\n"
            "**无法连接**（网络不可达、连接被拒绝或 DNS 失败）。请逐项确认：\n"
            "- 文档服务进程是否在监听、防火墙是否放行；\n"
            "- URL 是否可从**当前运行管理界面的环境**访问（与浏览器能打开不等价）；\n"
            "- 在 **Docker** 中访问宿主机时，请使用 `host.docker.internal` 替代 `localhost`。"
            f"{ssl_hint}"
        )

    if isinstance(exc, httpx.RequestError):
        return f"{addr_line}\n\n**请求失败**（{type(exc).__name__}）：{exc}"

    if isinstance(exc, json.JSONDecodeError):
        return (
            f"{addr_line}\n\n"
            "**响应不是合法 JSON**，可能指向了 HTML 错误页、登录页或重定向页。请确认 OpenAPI 文档的直链（如 `.../openapi.json` 或 `.../v3/api-docs`）。"
        )

    return f"{addr_line}\n\n**错误**：{type(exc).__name__} — {exc}"


def _build_modules_editor_dataframe(modules: list[Module]) -> pd.DataFrame:
    """由模块列表构建「模块状态管理」表格数据（时间为北京时间 naive）。"""
    rows: list[dict[str, Any]] = []
    for module in modules:
        rows.append(
            {
                "模块名称": module.name,
                "是否发布服务": bool(module.manual_control),
                "存活状态": bool(module.is_active),
                "最后心跳": naive_utc_to_beijing_naive(module.last_check_time),
                "发现时间": naive_utc_to_beijing_naive(module.created_at),
            }
        )
    return pd.DataFrame(rows)


def _module_status_column_config() -> dict[str, Any]:
    """``st.data_editor`` 列配置（模块状态表）。"""
    return {
        "是否发布服务": st.column_config.CheckboxColumn(
            "发布服务?",
            help="勾选后，该模块将暴露给 MCP 客户端",
            default=False,
        ),
        "存活状态": st.column_config.CheckboxColumn(
            "存活?",
            disabled=True,
            help="自动检测的服务状态，不可手动修改",
        ),
        "最后心跳": st.column_config.DatetimeColumn(
            "最后心跳时间（北京时间）",
            format="MM-DD HH:mm",
            disabled=True,
        ),
        "发现时间": st.column_config.DatetimeColumn(
            "发现时间（北京时间）",
            format="MM-DD HH:mm",
            disabled=True,
        ),
    }


async def refresh_modules_async(project_name: str, db_path: str) -> tuple[bool, str]:
    """异步执行模块同步（服务发现 + 默认随后变更检测与通知）。

    与定时任务、任务页「执行服务发现」一致：在同步模块列表后执行 ``run_change_detection``，
    以便拉取 OpenAPI 并触发订阅通知。

    Args:
        project_name: 项目名
        db_path: 数据库文件路径（与 ``get_monitor_service`` 所用库一致，参数保留以兼容调用方）

    Returns:
        Tuple[bool, str]: (成功标志, 消息)
    """
    try:
        _ = db_path  # 与 DatabaseRepository 路径一致；实际路径以 settings 为准
        monitor_service = get_monitor_service(project_name)
        result = await monitor_service.run_service_discovery(auto_detect_changes=True)
        message = "✅ 模块同步成功"
        if "change_detection" in result:
            cd = result["change_detection"]
            message += (
                f"，变更检测：检查 {cd.get('checked_modules', 0)} 个模块，"
                f"发现 {cd.get('changed_modules', 0)} 个变更"
            )
        return (True, message)
    except Exception as e:
        return (False, f"❌ 同步失败: {str(e)}")


def render_modules_page():
    """渲染模块管理页面

    交互式控制台，支持直接勾选开启/关闭服务。
    """
    st.title("🎛️ MCP API 网关管理")
    st.markdown("控制哪些模块可以被 LLM (Cursor/Windsurf) 访问。")

    # 获取数据库路径与项目
    db_path = get_database_path()
    db_repo = DatabaseRepository(db_path=db_path)
    projects = db_repo.list_projects(include_inactive=False)
    project_names = [p["name"] for p in projects] if projects else [settings.default_project_name]
    selected_project = st.selectbox(
        "当前项目",
        options=project_names,
        index=project_names.index(settings.default_project_name)
        if settings.default_project_name in project_names
        else 0,
        key="selected_project_modules",
        help="当前页面所有操作都作用于该项目",
    )
    selected_project_config = get_project_runtime_config(db_repo, selected_project)

    # 配置信息区域
    with st.expander("⚙️ 配置信息", expanded=False):
        col1, col2 = st.columns(2)
        with col1:
            st.text_input("数据库路径", value=db_path, disabled=True, key="db_path_display")
            st.text_input(
                "文档来源类型",
                value=selected_project_config["doc_source_type"],
                disabled=True,
                key="doc_source_type_display",
            )
        with col2:
            st.text_input(
                "文档基础地址",
                value=selected_project_config["doc_base_url"],
                disabled=True,
                key="doc_base_url_display",
            )
            st.text_input(
                "OpenAPI 文档地址",
                value=selected_project_config["openapi_url"],
                disabled=True,
                key="openapi_url_display",
            )

        if selected_project_config["doc_source_type"] == "swagger_resources":
            is_url_valid, _ = validate_url(selected_project_config["doc_base_url"])
            if is_url_valid:
                st.info(
                    f"💡 将从 `{selected_project_config['doc_base_url']}/swagger-resources` 同步项目 `{selected_project}` 的模块"
                )
            else:
                st.error(f"❌ 当前项目文档基础地址无效: {selected_project_config['doc_base_url']}")
        else:
            is_url_valid = bool(selected_project_config["openapi_url"])
            if is_url_valid:
                st.info(
                    f"💡 将从 `{selected_project_config['openapi_url']}` 读取项目 `{selected_project}` 的 OpenAPI 文档"
                )
            else:
                st.error("❌ 当前项目 OpenAPI 文档地址为空")

    # 操作按钮区域
    col1, col2, col3 = st.columns([1, 1, 4])
    with col1:
        sync_disabled = not is_url_valid
        if sync_disabled:
            st.button(
                "🔄 同步模块",
                type="primary",
                width="stretch",
                disabled=True,
                help="URL 无效，无法同步",
            )
        else:
            if st.button("🔄 同步模块", type="primary", width="stretch"):
                with st.spinner("正在同步模块..."):
                    success, message = asyncio.run(refresh_modules_async(selected_project, db_path))
                    if success:
                        st.success(f"{message}（项目: {selected_project}）")
                        st.rerun()
                    else:
                        st.error(message)

    with col2:
        if st.button("🔄 刷新页面", width="stretch"):
            st.rerun()

    st.divider()

    try:
        # 初始化依赖
        with st.expander("🧩 项目配置管理", expanded=False):
            st.markdown("为不同项目配置不同文档来源（`swagger_resources` / `openapi_json`）。")
            if projects:
                project_df = pd.DataFrame(
                    [
                        {
                            "项目": p["name"],
                            "来源类型": p["doc_source_type"],
                            "基础地址": p["doc_base_url"] or "-",
                            "OpenAPI地址": p["openapi_url"] or "-",
                            "默认模块": (p.get("default_module_name") or "-"),
                            "快照保留": p.get("snapshot_history_keep")
                            if p.get("snapshot_history_keep") is not None
                            else DEFAULT_SNAPSHOT_HISTORY_KEEP,
                            "通知模板": p.get("notification_template_key")
                            or DEFAULT_NOTIFICATION_TEMPLATE_KEY,
                            "状态": "启用" if p["is_active"] else "停用",
                        }
                        for p in projects
                    ]
                )
                st.dataframe(project_df, use_container_width=True, hide_index=True)

            with st.form("project_upsert_form"):
                st.markdown("#### 新增/更新项目")
                form_project_name = st.text_input("项目名 *", value="")
                form_source_type = st.selectbox(
                    "文档来源类型", options=["swagger_resources", "openapi_json"]
                )
                form_doc_base_url = st.text_input(
                    "文档基础地址（swagger_resources 使用）", value=""
                )
                form_openapi_url = st.text_input("OpenAPI 文档地址（openapi_json 使用）", value="")
                form_default_module = st.text_input(
                    "默认模块名（openapi_json）",
                    value="",
                    help="留空则使用全局默认；单文档模式通常需要指定模块名。",
                )
                form_snapshot_keep = st.number_input(
                    "快照历史保留条数",
                    min_value=1,
                    max_value=100,
                    value=DEFAULT_SNAPSHOT_HISTORY_KEEP,
                    help="每个项目-模块在库中最多保留的快照条数，超出则裁剪最旧记录。",
                )
                form_notif_template = st.selectbox(
                    "通知模板",
                    options=[DEFAULT_NOTIFICATION_TEMPLATE_KEY],
                    index=0,
                    help="当前仅支持简化默认模板。",
                )
                form_submit = st.form_submit_button("💾 保存项目")
                if form_submit:
                    if not form_project_name.strip():
                        st.error("❌ 项目名不能为空")
                    elif form_source_type == "swagger_resources" and not form_doc_base_url.strip():
                        st.error("❌ swagger_resources 模式必须填写文档基础地址")
                    elif form_source_type == "openapi_json" and not form_openapi_url.strip():
                        st.error("❌ openapi_json 模式必须填写 OpenAPI 文档地址")
                    else:
                        db_repo.upsert_project(
                            name=form_project_name.strip(),
                            doc_source_type=form_source_type,
                            doc_base_url=form_doc_base_url.strip() or None,
                            openapi_url=form_openapi_url.strip() or None,
                            is_active=True,
                            default_module_name=form_default_module.strip() or None,
                            snapshot_history_keep=int(form_snapshot_keep),
                            notification_template_key=str(form_notif_template),
                        )
                        st.success(f"✅ 项目 {form_project_name.strip()} 已保存")
                        st.rerun()

            st.markdown("#### 项目维护")
            maintain_project = st.selectbox(
                "选择项目",
                options=project_names,
                key="project_maintain_select",
            )
            col_project1, col_project2 = st.columns(2)
            with col_project1:
                if st.button("⏸️ 停用项目", key="project_deactivate_btn"):
                    try:
                        affected = db_repo.set_project_active(maintain_project, False)
                        if affected > 0:
                            st.success(f"✅ 项目 {maintain_project} 已停用")
                            st.rerun()
                        else:
                            st.warning(f"⚠️ 未找到项目 {maintain_project}")
                    except ValueError as e:
                        st.error(f"❌ {str(e)}")
            with col_project2:
                if st.button("🗑️ 删除项目", key="project_delete_btn"):
                    try:
                        affected = db_repo.delete_project(maintain_project)
                        if affected > 0:
                            st.success(f"✅ 项目 {maintain_project} 已删除")
                            st.rerun()
                        else:
                            st.warning(f"⚠️ 未找到项目 {maintain_project}")
                    except ValueError as e:
                        st.error(f"❌ {str(e)}")

        get_all_uc = GetAllModulesUseCase(db_repo)
        toggle_uc = ToggleServiceUseCase(db_repo)

        # 获取所有模块
        modules: list[Module] = get_all_uc.execute(project_name=selected_project)

        if not modules:
            st.info("📭 暂无模块数据，请先运行服务发现同步模块信息。")
            return

        # --- 1. 核心指标区 ---
        total = len(modules)
        active_nodes = sum(1 for m in modules if m.is_active)
        serving_nodes = sum(1 for m in modules if m.manual_control)

        col1, col2, col3 = st.columns(3)
        col1.metric("📦 总模块数", total)
        col2.metric("🟢 存活节点", active_nodes, help="Swagger 扫描到的在线服务")
        serving_percentage = f"{serving_nodes / total:.0%}" if total > 0 else "0%"
        col3.metric(
            "🚀 提供服务中",
            serving_nodes,
            delta=serving_percentage,
            help="已人工审核通过，LLM 可调用的服务",
        )

        st.divider()

        # --- 2. 交互式管理表格 ---
        st.subheader("模块状态管理")

        df = _build_modules_editor_dataframe(modules)

        # 保存原始状态到 session_state（用于比较变更）
        if "original_module_status" not in st.session_state:
            st.session_state.original_module_status = {
                row["模块名称"]: row["是否发布服务"] for _, row in df.iterrows()
            }

        edited_df = st.data_editor(
            df,
            column_config=_module_status_column_config(),
            disabled=["模块名称"],
            hide_index=True,
            width="stretch",
            key="module_editor",
        )

        # --- 3. 保存更改按钮 ---
        if st.button("💾 保存更改", type="primary", width="stretch"):
            # 比较变更
            current_status = edited_df.set_index("模块名称")["是否发布服务"].to_dict()
            original_status = st.session_state.original_module_status

            changes_count = 0
            for name, new_status in current_status.items():
                old_status = original_status.get(name)
                if new_status != old_status:
                    try:
                        toggle_uc.execute(name, new_status, project_name=selected_project)
                        changes_count += 1
                    except Exception as e:
                        st.error(f"更新模块 {name} 失败: {str(e)}")

            if changes_count > 0:
                st.success(f"✅ 成功更新 {changes_count} 个模块的状态！")
                # 更新原始状态
                st.session_state.original_module_status = current_status
                st.rerun()
            else:
                st.info("ℹ️ 没有检测到变更。")

        st.divider()

        # --- 4. 模块详情透视区 ---
        st.subheader("🔍 模块详情透视镜")
        st.markdown("选择模块查看其实时接口列表（从 Swagger 实时抓取）")

        # 模块选择器
        module_names = [m.name for m in sorted(modules, key=lambda x: x.name)]
        selected_module = st.selectbox(
            "选择要透视的模块",
            options=[""] + module_names,
            index=0,
            key="peek_module_selector",
            help="选择一个模块来查看其接口列表",
        )

        if selected_module:
            # 初始化透视用例
            peek_uc = PeekModuleApisUseCase(
                base_url=selected_project_config["doc_base_url"],
                project_name=selected_project,
                doc_source_type=selected_project_config["doc_source_type"],
                openapi_url=selected_project_config["openapi_url"],
                default_module_name=selected_project_config["default_module_name"],
            )

            # 检查 URL 是否有效
            if selected_project_config["doc_source_type"] == "swagger_resources":
                is_url_valid, _ = validate_url(selected_project_config["doc_base_url"])
            else:
                is_url_valid = True

            if not is_url_valid:
                st.warning("⚠️ Swagger URL 无效，无法透视模块。请先配置正确的 URL。")
            else:
                # 实时抓取并展示
                with st.spinner(f"正在从 Swagger 抓取模块 '{selected_module}' 的接口列表..."):
                    try:
                        api_list = asyncio.run(peek_uc.execute(selected_module))

                        if api_list:
                            st.success(f"✅ 成功获取 {len(api_list)} 个接口")

                            # 显示统计信息
                            col1, col2, col3 = st.columns(3)
                            methods_count = {}
                            for api in api_list:
                                method = api["method"]
                                methods_count[method] = methods_count.get(method, 0) + 1

                            with col1:
                                st.metric("接口总数", len(api_list))
                            with col2:
                                st.metric("GET 接口", methods_count.get("GET", 0))
                            with col3:
                                st.metric("POST 接口", methods_count.get("POST", 0))

                            # 准备显示数据（简化表格）
                            display_data = []
                            for api in api_list:
                                tags_str = (
                                    ", ".join(api.get("tags", [])) if api.get("tags") else "-"
                                )
                                desc_text = (
                                    api.get("description", "") or api.get("summary", "") or "-"
                                )
                                # 截断过长的描述
                                if len(desc_text) > 50:
                                    desc_text = desc_text[:50] + "..."

                                display_data.append(
                                    {
                                        "方法": api["method"],
                                        "路径": api["path"],
                                        "描述": desc_text,
                                        "标签": tags_str,
                                    }
                                )

                            api_df_display = pd.DataFrame(display_data)

                            st.dataframe(
                                api_df_display,
                                width="stretch",
                                hide_index=True,
                                height=400,
                            )

                            st.divider()

                            # 详细信息（可折叠卡片）
                            st.subheader("📋 接口详情")
                            for api in api_list:
                                # 构建卡片标题
                                method_badge = {
                                    "GET": "🟢",
                                    "POST": "🔵",
                                    "PUT": "🟡",
                                    "DELETE": "🔴",
                                    "PATCH": "🟣",
                                }.get(api["method"], "⚪")

                                card_title = f"{method_badge} {api['method']} {api['path']}"

                                with st.expander(card_title, expanded=False):
                                    # 基本信息
                                    col1, col2 = st.columns(2)
                                    with col1:
                                        if api.get("description"):
                                            st.markdown(f"**描述**: {api['description']}")
                                        if api.get("summary"):
                                            st.markdown(f"**摘要**: {api['summary']}")
                                        if api.get("operationId"):
                                            st.markdown(f"**操作ID**: `{api['operationId']}`")
                                    with col2:
                                        if api.get("tags"):
                                            tags_str = ", ".join(
                                                [f"`{tag}`" for tag in api["tags"]]
                                            )
                                            st.markdown(f"**标签**: {tags_str}")

                                    st.divider()

                                    # 参数部分
                                    parameters = api.get("parameters", [])
                                    if parameters:
                                        st.markdown("### 📥 请求参数")

                                        # 分离不同类型的参数
                                        query_params = []
                                        path_params = []
                                        header_params = []
                                        body_params = []

                                        for param in parameters:
                                            param_in = param.get("in", "").lower()
                                            if param_in == "query":
                                                query_params.append(param)
                                            elif param_in == "path":
                                                path_params.append(param)
                                            elif param_in == "header":
                                                header_params.append(param)
                                            elif param_in == "body":
                                                body_params.append(param)

                                        # 显示 Query 参数（表格）
                                        if query_params:
                                            st.markdown("**Query 参数**")
                                            query_data = []
                                            for param in query_params:
                                                schema = param.get("schema", {})
                                                param_type = schema.get("type", "string")
                                                if "format" in schema:
                                                    param_type = f"{param_type}({schema['format']})"

                                                query_data.append(
                                                    {
                                                        "参数名": param.get("name", ""),
                                                        "类型": param_type,
                                                        "必填": "✅"
                                                        if param.get("required", False)
                                                        else "❌",
                                                        "描述": param.get("description", "-"),
                                                    }
                                                )
                                            st.dataframe(
                                                pd.DataFrame(query_data),
                                                width="stretch",
                                                hide_index=True,
                                            )

                                        # 显示 Path 参数（表格）
                                        if path_params:
                                            st.markdown("**Path 参数**")
                                            path_data = []
                                            for param in path_params:
                                                schema = param.get("schema", {})
                                                param_type = schema.get("type", "string")
                                                if "format" in schema:
                                                    param_type = f"{param_type}({schema['format']})"

                                                path_data.append(
                                                    {
                                                        "参数名": param.get("name", ""),
                                                        "类型": param_type,
                                                        "必填": "✅"
                                                        if param.get("required", False)
                                                        else "❌",
                                                        "描述": param.get("description", "-"),
                                                    }
                                                )
                                            st.dataframe(
                                                pd.DataFrame(path_data),
                                                width="stretch",
                                                hide_index=True,
                                            )

                                        # 显示 Header 参数（表格）
                                        if header_params:
                                            st.markdown("**Header 参数**")
                                            header_data = []
                                            for param in header_params:
                                                schema = param.get("schema", {})
                                                param_type = schema.get("type", "string")

                                                header_data.append(
                                                    {
                                                        "参数名": param.get("name", ""),
                                                        "类型": param_type,
                                                        "必填": "✅"
                                                        if param.get("required", False)
                                                        else "❌",
                                                        "描述": param.get("description", "-"),
                                                    }
                                                )
                                            st.dataframe(
                                                pd.DataFrame(header_data),
                                                width="stretch",
                                                hide_index=True,
                                            )

                                        # 显示 Body 参数（JSON 可视化）
                                        if body_params:
                                            st.markdown("**Body 参数**")
                                            for body_param in body_params:
                                                body_schema = body_param.get("schema", {})
                                                if body_schema:
                                                    st.json(body_schema)

                                        if (
                                            not query_params
                                            and not path_params
                                            and not header_params
                                            and not body_params
                                        ):
                                            st.info("无参数")
                                    else:
                                        st.info("📥 无请求参数")

                                    st.divider()

                                    # 响应部分（只显示 200）
                                    responses = api.get("responses", {})
                                    if responses:
                                        st.markdown("### 📤 响应定义")

                                        # 只显示 200 状态码的响应
                                        response_200 = responses.get("200")
                                        if response_200:
                                            st.markdown("**200 OK**")
                                            if response_200.get("description"):
                                                st.markdown(f"*{response_200['description']}*")

                                            # 显示响应 schema
                                            response_schema = response_200.get("schema")
                                            if response_schema:
                                                st.json(response_schema)
                                            else:
                                                st.info("无响应体定义")
                                        else:
                                            st.info("无 200 响应定义")
                                    else:
                                        st.info("📤 无响应定义")

                                    st.markdown("---")
                        else:
                            st.warning(f"⚠️ 模块 '{selected_module}' 没有找到任何接口")

                    except ValueError as e:
                        st.error(f"❌ {str(e)}")
                    except Exception as e:
                        st.error("❌ 透视模块失败：无法拉取或解析文档")
                        st.markdown(_format_peek_modules_error(e, selected_project_config))
                        with st.expander("技术详情（排错用）", expanded=False):
                            st.code(f"{type(e).__name__}: {e}", language="text")
                            st.code(traceback.format_exc(), language="python")

        st.divider()

        # --- 5. 底部调试区域 ---
        with st.expander("🕵️‍♂️ 系统日志与调试"):
            st.write("**调试信息**")
            if st.button("🔄 立即运行服务发现"):
                with st.spinner("正在扫描..."):
                    success, message = asyncio.run(refresh_modules_async(selected_project, db_path))
                    if success:
                        st.success(f"{message}（项目: {selected_project}）")
                        st.rerun()
                    else:
                        st.error(message)

            # 显示原始数据（调试用）
            with st.expander("📋 查看原始数据"):
                for module in sorted(modules, key=lambda m: m.name):
                    st.json(
                        {
                            "name": module.name,
                            "is_active": module.is_active,
                            "manual_control": module.manual_control,
                            "last_check_time": format_beijing_iso_offset(module.last_check_time),
                            "created_at": format_beijing_iso_offset(module.created_at),
                            "updated_at": format_beijing_iso_offset(module.updated_at),
                        }
                    )

    except FileNotFoundError as e:
        st.error(f"❌ 数据库文件未找到: {e}")
        st.info(f"💡 提示: 数据库路径应为 `{db_path}`")
    except Exception as e:
        st.error(f"❌ 加载模块数据失败: {e}")
        st.exception(e)
