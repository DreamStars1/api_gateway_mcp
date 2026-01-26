"""模块管理页面

交互式控制台，用于管理 API 模块的服务状态。
"""
import asyncio
import re
import streamlit as st
import pandas as pd
from typing import List, Optional, Tuple

from app.domain.models.module import Module
from app.infrastructure.adapters.database_repo import DatabaseRepository
from app.infrastructure.adapters.service_discovery import ServiceDiscovery
from app.application.use_cases.refresh_registry import RefreshRegistryUseCase
from app.application.use_cases.get_all_modules import GetAllModulesUseCase
from app.application.use_cases.toggle_service import ToggleServiceUseCase
from app.application.use_cases.peek_module_apis import PeekModuleApisUseCase
from app.infrastructure.config import settings
from app.infrastructure.config_manager import update_env_file, get_env_value


def get_database_path() -> str:
    """获取数据库路径
    
    默认使用项目根目录下的 data/api_gateway.db
    
    Returns:
        str: 数据库文件路径
    """
    db_path = settings.project_root / "data" / "api_gateway.db"
    return str(db_path)


def get_default_swagger_url() -> str:
    """获取默认的 Swagger 服务基础 URL
    
    优先级：
    1. .env 文件中的 SWAGGER_BASE_URL
    2. settings.swagger_base_url（如果设置）
    3. settings.api_base_url（默认值）
    
    Returns:
        str: 默认的 Swagger 服务基础 URL
    """
    # 先从 .env 文件读取
    env_value = get_env_value("SWAGGER_BASE_URL")
    if env_value:
        return env_value
    
    # 使用 settings 中的值（直接实现逻辑，避免方法调用问题）
    if settings.swagger_base_url:
        return settings.swagger_base_url
    return settings.api_base_url


def get_swagger_base_url() -> str:
    """获取 Swagger 服务的基础 URL（支持前端编辑）
    
    Returns:
        str: Swagger 服务的基础 URL
    """
    if "swagger_url" not in st.session_state:
        st.session_state.swagger_url = get_default_swagger_url()
    return st.session_state.swagger_url


def validate_url(url: str) -> Tuple[bool, Optional[str]]:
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
        r'^https?://'
        r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'
        r'localhost|'
        r'host\.docker\.internal|'
        r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'
        r'(?::\d+)?'
        r'(?:/?|[/?]\S+)$', re.IGNORECASE)
    
    if not url_pattern.match(url):
        return (False, "URL 格式不正确，应为: http://hostname:port 或 https://hostname:port\n支持的主机名: 域名、localhost、host.docker.internal、IP 地址")
    
    return (True, None)


async def refresh_modules_async(swagger_url: str, db_path: str) -> Tuple[bool, str]:
    """异步执行模块同步
    
    Args:
        swagger_url: Swagger 服务的基础 URL
        db_path: 数据库文件路径
        
    Returns:
        Tuple[bool, str]: (成功标志, 消息)
    """
    try:
        db_repo = DatabaseRepository(db_path=db_path)
        service_discovery = ServiceDiscovery(base_url=swagger_url, db_repo=db_repo)
        use_case = RefreshRegistryUseCase(service_discovery=service_discovery)
        return await use_case.execute()
    except Exception as e:
        return (False, f"❌ 同步失败: {str(e)}")


def render_modules_page():
    """渲染模块管理页面
    
    交互式控制台，支持直接勾选开启/关闭服务。
    """
    st.title("🎛️ MCP API 网关管理")
    st.markdown("控制哪些模块可以被 LLM (Cursor/Windsurf) 访问。")
    
    # 获取数据库路径和 Swagger URL
    db_path = get_database_path()
    default_swagger_url = get_default_swagger_url()
    
    # 初始化 session_state
    if "swagger_url" not in st.session_state:
        st.session_state.swagger_url = default_swagger_url
    
    # 配置信息区域
    with st.expander("⚙️ 配置信息", expanded=False):
        col1, col2 = st.columns(2)
        with col1:
            st.text_input("数据库路径", value=db_path, disabled=True, key="db_path_display")
        with col2:
            new_swagger_url = st.text_input(
                "Swagger URL",
                value=st.session_state.swagger_url,
                key="swagger_url_input",
                help="输入 Swagger 服务的基础 URL，例如: http://localhost:8081。修改后将保存到 .env 文件。"
            )
            if new_swagger_url != st.session_state.swagger_url:
                is_valid, error_msg = validate_url(new_swagger_url)
                if is_valid:
                    # 更新 session_state
                    st.session_state.swagger_url = new_swagger_url.strip()
                    
                    # 保存到 .env 文件
                    if update_env_file("SWAGGER_BASE_URL", new_swagger_url.strip()):
                        st.success("✅ URL 已更新并保存到配置文件")
                        # 重新加载配置（可选，如果需要立即生效）
                        # 注意：pydantic-settings 不会自动重新加载，需要重启应用
                        st.info("💡 配置已保存，重启应用后生效")
                    else:
                        st.warning("⚠️ URL 已更新，但保存到配置文件失败")
                else:
                    st.warning(f"⚠️ {error_msg}")
        
        # 验证当前 URL
        current_url = st.session_state.swagger_url
        is_url_valid, _ = validate_url(current_url)
        if is_url_valid:
            st.info(f"💡 将从 `{current_url}/swagger-resources` 同步模块信息")
        else:
            st.error(f"❌ 当前 URL 无效: {current_url}")
        
        col_reset1, _ = st.columns([1, 5])
        with col_reset1:
            if st.button("🔄 重置为默认值", width='stretch'):
                st.session_state.swagger_url = default_swagger_url
                # 同时清除 .env 文件中的配置
                update_env_file("SWAGGER_BASE_URL", default_swagger_url)
                st.rerun()
    
    # 操作按钮区域
    col1, col2, col3 = st.columns([1, 1, 4])
    with col1:
        sync_disabled = not is_url_valid
        if sync_disabled:
            st.button(
                "🔄 同步模块",
                type="primary",
                width='stretch',
                disabled=True,
                help="URL 无效，无法同步"
            )
        else:
            if st.button("🔄 同步模块", type="primary", width='stretch'):
                with st.spinner("正在同步模块..."):
                    success, message = asyncio.run(refresh_modules_async(st.session_state.swagger_url, db_path))
                    if success:
                        st.success(message)
                        st.rerun()
                    else:
                        st.error(message)
    
    with col2:
        if st.button("🔄 刷新页面", width='stretch'):
            st.rerun()
    
    st.divider()
    
    try:
        # 初始化依赖
        db_repo = DatabaseRepository(db_path=db_path)
        get_all_uc = GetAllModulesUseCase(db_repo)
        toggle_uc = ToggleServiceUseCase(db_repo)
        
        # 获取所有模块
        modules: List[Module] = get_all_uc.execute()
        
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
        serving_percentage = f"{serving_nodes/total:.0%}" if total > 0 else "0%"
        col3.metric("🚀 提供服务中", serving_nodes, delta=serving_percentage, help="已人工审核通过，LLM 可调用的服务")
        
        st.divider()
        
        # --- 2. 交互式管理表格 ---
        st.subheader("模块状态管理")
        
        # 准备数据
        data = []
        for module in modules:
            data.append({
                "模块名称": module.name,
                "是否发布服务": bool(module.manual_control),
                "存活状态": bool(module.is_active),
                "最后心跳": module.last_check_time,
                "发现时间": module.created_at,
            })
        
        df = pd.DataFrame(data)
        
        # 保存原始状态到 session_state（用于比较变更）
        if "original_module_status" not in st.session_state:
            st.session_state.original_module_status = {
                row["模块名称"]: row["是否发布服务"] for _, row in df.iterrows()
            }
        
        # 使用 data_editor
        edited_df = st.data_editor(
            df,
            column_config={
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
                    "最后心跳时间",
                    format="MM-DD HH:mm",
                    disabled=True,
                ),
                "发现时间": st.column_config.DatetimeColumn(
                    "发现时间",
                    format="MM-DD HH:mm",
                    disabled=True,
                ),
            },
            disabled=["模块名称"],
            hide_index=True,
            width='stretch',
            key="module_editor"
        )
        
        # --- 3. 保存更改按钮 ---
        if st.button("💾 保存更改", type="primary", width='stretch'):
            # 比较变更
            current_status = edited_df.set_index("模块名称")["是否发布服务"].to_dict()
            original_status = st.session_state.original_module_status
            
            changes_count = 0
            for name, new_status in current_status.items():
                old_status = original_status.get(name)
                if new_status != old_status:
                    try:
                        toggle_uc.execute(name, new_status)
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
            help="选择一个模块来查看其接口列表"
        )
        
        if selected_module:
            # 初始化透视用例
            peek_uc = PeekModuleApisUseCase(base_url=st.session_state.swagger_url)
            
            # 检查 URL 是否有效
            is_url_valid, _ = validate_url(st.session_state.swagger_url)
            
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
                                tags_str = ", ".join(api.get("tags", [])) if api.get("tags") else "-"
                                summary = api.get("summary", "") or api.get("description", "") or "-"
                                # 截断过长的摘要
                                if len(summary) > 50:
                                    summary = summary[:50] + "..."
                                
                                display_data.append({
                                    "方法": api["method"],
                                    "路径": api["path"],
                                    "摘要": summary,
                                    "标签": tags_str,
                                })
                            
                            api_df_display = pd.DataFrame(display_data)
                            
                            st.dataframe(
                                api_df_display,
                                width='stretch',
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
                                        if api.get("summary"):
                                            st.markdown(f"**摘要**: {api['summary']}")
                                        if api.get("operationId"):
                                            st.markdown(f"**操作ID**: `{api['operationId']}`")
                                    with col2:
                                        if api.get("tags"):
                                            tags_str = ", ".join([f"`{tag}`" for tag in api["tags"]])
                                            st.markdown(f"**标签**: {tags_str}")
                                    
                                    if api.get("description"):
                                        st.markdown(f"**描述**: {api['description']}")
                                    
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
                                                
                                                query_data.append({
                                                    "参数名": param.get("name", ""),
                                                    "类型": param_type,
                                                    "必填": "✅" if param.get("required", False) else "❌",
                                                    "描述": param.get("description", "-"),
                                                })
                                            st.dataframe(pd.DataFrame(query_data), width='stretch', hide_index=True)
                                        
                                        # 显示 Path 参数（表格）
                                        if path_params:
                                            st.markdown("**Path 参数**")
                                            path_data = []
                                            for param in path_params:
                                                schema = param.get("schema", {})
                                                param_type = schema.get("type", "string")
                                                if "format" in schema:
                                                    param_type = f"{param_type}({schema['format']})"
                                                
                                                path_data.append({
                                                    "参数名": param.get("name", ""),
                                                    "类型": param_type,
                                                    "必填": "✅" if param.get("required", False) else "❌",
                                                    "描述": param.get("description", "-"),
                                                })
                                            st.dataframe(pd.DataFrame(path_data), width='stretch', hide_index=True)
                                        
                                        # 显示 Header 参数（表格）
                                        if header_params:
                                            st.markdown("**Header 参数**")
                                            header_data = []
                                            for param in header_params:
                                                schema = param.get("schema", {})
                                                param_type = schema.get("type", "string")
                                                
                                                header_data.append({
                                                    "参数名": param.get("name", ""),
                                                    "类型": param_type,
                                                    "必填": "✅" if param.get("required", False) else "❌",
                                                    "描述": param.get("description", "-"),
                                                })
                                            st.dataframe(pd.DataFrame(header_data), width='stretch', hide_index=True)
                                        
                                        # 显示 Body 参数（JSON 可视化）
                                        if body_params:
                                            st.markdown("**Body 参数**")
                                            for body_param in body_params:
                                                body_schema = body_param.get("schema", {})
                                                if body_schema:
                                                    st.json(body_schema)
                                        
                                        if not query_params and not path_params and not header_params and not body_params:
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
                        st.error(f"❌ 抓取失败: {str(e)}")
                        st.exception(e)
        
        st.divider()
        
        # --- 5. 底部调试区域 ---
        with st.expander("🕵️‍♂️ 系统日志与调试"):
            st.write("**调试信息**")
            if st.button("🔄 立即运行服务发现"):
                with st.spinner("正在扫描..."):
                    success, message = asyncio.run(refresh_modules_async(st.session_state.swagger_url, db_path))
                    if success:
                        st.success(message)
                        st.rerun()
                    else:
                        st.error(message)
            
            # 显示原始数据（调试用）
            with st.expander("📋 查看原始数据"):
                for module in sorted(modules, key=lambda m: m.name):
                    st.json({
                        "name": module.name,
                        "is_active": module.is_active,
                        "manual_control": module.manual_control,
                        "last_check_time": module.last_check_time.isoformat() if module.last_check_time else None,
                        "created_at": module.created_at.isoformat() if module.created_at else None,
                        "updated_at": module.updated_at.isoformat() if module.updated_at else None,
                    })
        
    except FileNotFoundError as e:
        st.error(f"❌ 数据库文件未找到: {e}")
        st.info(f"💡 提示: 数据库路径应为 `{db_path}`")
    except Exception as e:
        st.error(f"❌ 加载模块数据失败: {e}")
        st.exception(e)
