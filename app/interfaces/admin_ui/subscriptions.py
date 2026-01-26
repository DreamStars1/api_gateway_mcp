"""订阅管理页面

管理 API 模块的变更通知订阅关系。
"""
import streamlit as st
import pandas as pd
from typing import List, Dict, Any, Optional, Tuple
import re

from app.infrastructure.adapters.database_repo import DatabaseRepository
from app.application.use_cases.get_all_modules import GetAllModulesUseCase
from app.infrastructure.config import settings


def get_database_path() -> str:
    """获取数据库路径"""
    db_path = settings.project_root / "data" / "api_gateway.db"
    return str(db_path)


def validate_email(email: str) -> Tuple[bool, Optional[str]]:
    """验证邮箱格式
    
    Args:
        email: 待验证的邮箱
        
    Returns:
        Tuple[bool, Optional[str]]: (是否有效, 错误消息)
    """
    if not email or not email.strip():
        return (False, "邮箱不能为空")
    
    email_pattern = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')
    if not email_pattern.match(email.strip()):
        return (False, "邮箱格式不正确")
    
    return (True, None)


def validate_webhook_url(url: str) -> Tuple[bool, Optional[str]]:
    """验证飞书 Webhook URL 格式
    
    Args:
        url: 待验证的 URL
        
    Returns:
        Tuple[bool, Optional[str]]: (是否有效, 错误消息)
    """
    if not url or not url.strip():
        return (False, "Webhook URL 不能为空")
    
    url = url.strip()
    # 飞书 Webhook URL 通常以 https://open.feishu.cn/open-apis/bot/v2/hook/ 开头
    if not url.startswith("https://open.feishu.cn/open-apis/bot/v2/hook/"):
        return (False, "飞书 Webhook URL 格式不正确，应以 https://open.feishu.cn/open-apis/bot/v2/hook/ 开头")
    
    return (True, None)


def render_subscriptions_page():
    """渲染订阅管理页面"""
    st.title("📧 订阅管理")
    st.markdown("管理 API 模块的变更通知订阅关系。当模块发生接口变动时，系统会自动通知订阅者。")
    
    # 获取数据库路径
    db_path = get_database_path()
    
    try:
        # 初始化依赖
        db_repo = DatabaseRepository(db_path=db_path)
        get_all_uc = GetAllModulesUseCase(db_repo)
        
        # 获取所有模块
        modules = get_all_uc.execute()
        module_names = [m.name for m in modules] if modules else []
        
        if not module_names:
            st.warning("⚠️ 暂无模块数据，请先在「模块管理」页面同步模块信息。")
            return
        
        # 标签页：按模块查看 / 所有订阅者
        tab1, tab2 = st.tabs(["📋 按模块管理", "👥 所有订阅者"])
        
        with tab1:
            st.markdown("### 按模块管理订阅")
            
            # 选择模块
            selected_module = st.selectbox(
                "选择模块",
                options=module_names,
                key="selected_module_subscriptions"
            )
            
            if selected_module:
                # 获取该模块的订阅者
                subscribers = db_repo.get_all_subscribers(module_name=selected_module)
                
                # 显示订阅者列表
                if subscribers:
                    st.markdown(f"#### {selected_module} 的订阅者 ({len(subscribers)} 个)")
                    
                    # 创建 DataFrame 用于显示
                    df_data = []
                    for sub in subscribers:
                        status = "✅ 活跃" if sub["is_active"] else "❌ 已停用"
                        df_data.append({
                            "ID": sub["id"],
                            "订阅者": sub["subscriber_name"],
                            "通知方式": "📧 邮件" if sub["notification_type"] == "email" else "💬 飞书",
                            "通知地址": sub["notification_address"],
                            "状态": status
                        })
                    
                    df = pd.DataFrame(df_data)
                    st.dataframe(df, use_container_width=True, hide_index=True)
                    
                    # 操作按钮
                    col1, col2, col3 = st.columns(3)
                    
                    with col1:
                        if st.button("➕ 添加订阅者", key=f"add_{selected_module}"):
                            st.session_state[f"show_add_form_{selected_module}"] = True
                            st.rerun()
                    
                    with col2:
                        if st.button("🔄 刷新", key=f"refresh_{selected_module}"):
                            st.rerun()
                
                else:
                    st.info(f"📭 模块 {selected_module} 暂无订阅者")
                    
                    # 添加订阅者按钮
                    if st.button("➕ 添加第一个订阅者", key=f"add_first_{selected_module}"):
                        st.session_state[f"show_add_form_{selected_module}"] = True
                        st.rerun()
                
                # 添加订阅者表单（移到 if/else 分支之外，确保无论有没有订阅者都能显示）
                if st.session_state.get(f"show_add_form_{selected_module}", False):
                    st.divider()
                    with st.form(f"add_subscriber_form_{selected_module}"):
                        st.markdown("#### 添加新订阅者")
                        
                        subscriber_name = st.text_input("订阅者姓名 *", key=f"name_{selected_module}")
                        notification_type = st.selectbox(
                            "通知方式 *",
                            options=["email", "feishu"],
                            format_func=lambda x: "📧 邮件" if x == "email" else "💬 飞书",
                            key=f"type_{selected_module}"
                        )
                        
                        if notification_type == "email":
                            notification_address = st.text_input(
                                "邮箱地址 *",
                                key=f"address_{selected_module}",
                                help="输入订阅者的邮箱地址"
                            )
                            is_valid, error_msg = validate_email(notification_address)
                        else:
                            notification_address = st.text_input(
                                "飞书 Webhook URL *",
                                key=f"address_{selected_module}",
                                help="输入飞书机器人的 Webhook URL"
                            )
                            is_valid, error_msg = validate_webhook_url(notification_address)
                        
                        col_submit, col_cancel = st.columns(2)
                        with col_submit:
                            submitted = st.form_submit_button("✅ 添加", type="primary")
                        with col_cancel:
                            cancelled = st.form_submit_button("❌ 取消")
                        
                        if cancelled:
                            st.session_state[f"show_add_form_{selected_module}"] = False
                            st.rerun()
                        
                        if submitted:
                            if not subscriber_name or not subscriber_name.strip():
                                st.error("❌ 订阅者姓名不能为空")
                            elif not is_valid:
                                st.error(f"❌ {error_msg}")
                            else:
                                try:
                                    db_repo.add_subscriber(
                                        module_name=selected_module,
                                        subscriber_name=subscriber_name.strip(),
                                        notification_type=notification_type,
                                        notification_address=notification_address.strip()
                                    )
                                    st.success(f"✅ 已为模块 {selected_module} 添加订阅者 {subscriber_name}")
                                    st.session_state[f"show_add_form_{selected_module}"] = False
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"❌ 添加失败: {str(e)}")
        
        with tab2:
            st.markdown("### 所有订阅者")
            
            # 获取所有订阅者
            all_subscribers = db_repo.get_all_subscribers()
            
            if all_subscribers:
                # 筛选选项
                col_filter1, col_filter2 = st.columns(2)
                with col_filter1:
                    filter_module = st.selectbox(
                        "筛选模块",
                        options=["全部"] + module_names,
                        key="filter_module_all"
                    )
                with col_filter2:
                    filter_status = st.selectbox(
                        "筛选状态",
                        options=["全部", "活跃", "已停用"],
                        key="filter_status_all"
                    )
                
                # 应用筛选
                filtered_subscribers = all_subscribers
                if filter_module != "全部":
                    filtered_subscribers = [s for s in filtered_subscribers if s["module_name"] == filter_module]
                if filter_status != "全部":
                    is_active_filter = filter_status == "活跃"
                    filtered_subscribers = [s for s in filtered_subscribers if s["is_active"] == is_active_filter]
                
                st.markdown(f"#### 共 {len(filtered_subscribers)} 个订阅者")
                
                # 创建 DataFrame
                df_data = []
                for sub in filtered_subscribers:
                    status = "✅ 活跃" if sub["is_active"] else "❌ 已停用"
                    df_data.append({
                        "ID": sub["id"],
                        "模块": sub["module_name"],
                        "订阅者": sub["subscriber_name"],
                        "通知方式": "📧 邮件" if sub["notification_type"] == "email" else "💬 飞书",
                        "通知地址": sub["notification_address"],
                        "状态": status
                    })
                
                df = pd.DataFrame(df_data)
                st.dataframe(df, use_container_width=True, hide_index=True)
                
                # 批量操作
                st.markdown("#### 批量操作")
                col_batch1, col_batch2 = st.columns(2)
                
                with col_batch1:
                    if st.button("➕ 添加订阅者", key="add_all"):
                        st.session_state["show_add_form_all"] = True
                        st.rerun()
                
                # 添加订阅者表单（全局）
                if st.session_state.get("show_add_form_all", False):
                    with st.form("add_subscriber_form_all"):
                        st.markdown("#### 添加新订阅者")
                        
                        selected_module_add = st.selectbox(
                            "模块 *",
                            options=module_names,
                            key="module_add_all"
                        )
                        subscriber_name = st.text_input("订阅者姓名 *", key="name_add_all")
                        notification_type = st.selectbox(
                            "通知方式 *",
                            options=["email", "feishu"],
                            format_func=lambda x: "📧 邮件" if x == "email" else "💬 飞书",
                            key="type_add_all"
                        )
                        
                        if notification_type == "email":
                            notification_address = st.text_input(
                                "邮箱地址 *",
                                key="address_add_all"
                            )
                            is_valid, error_msg = validate_email(notification_address)
                        else:
                            notification_address = st.text_input(
                                "飞书 Webhook URL *",
                                key="address_add_all"
                            )
                            is_valid, error_msg = validate_webhook_url(notification_address)
                        
                        col_submit, col_cancel = st.columns(2)
                        with col_submit:
                            submitted = st.form_submit_button("✅ 添加", type="primary")
                        with col_cancel:
                            cancelled = st.form_submit_button("❌ 取消")
                        
                        if cancelled:
                            st.session_state["show_add_form_all"] = False
                            st.rerun()
                        
                        if submitted:
                            if not subscriber_name or not subscriber_name.strip():
                                st.error("❌ 订阅者姓名不能为空")
                            elif not is_valid:
                                st.error(f"❌ {error_msg}")
                            else:
                                try:
                                    db_repo.add_subscriber(
                                        module_name=selected_module_add,
                                        subscriber_name=subscriber_name.strip(),
                                        notification_type=notification_type,
                                        notification_address=notification_address.strip()
                                    )
                                    st.success(f"✅ 已为模块 {selected_module_add} 添加订阅者 {subscriber_name}")
                                    st.session_state["show_add_form_all"] = False
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"❌ 添加失败: {str(e)}")
                
                # 编辑/删除订阅者
                st.markdown("#### 编辑订阅者")
                edit_id = st.number_input(
                    "输入订阅者 ID",
                    min_value=1,
                    value=1,
                    key="edit_subscriber_id"
                )
                
                # 查找订阅者
                subscriber_to_edit = next((s for s in all_subscribers if s["id"] == edit_id), None)
                
                if subscriber_to_edit:
                    with st.form(f"edit_subscriber_form_{edit_id}"):
                        st.markdown(f"#### 编辑订阅者 ID: {edit_id}")
                        
                        new_name = st.text_input(
                            "订阅者姓名",
                            value=subscriber_to_edit["subscriber_name"],
                            key=f"edit_name_{edit_id}"
                        )
                        new_type = st.selectbox(
                            "通知方式",
                            options=["email", "feishu"],
                            index=0 if subscriber_to_edit["notification_type"] == "email" else 1,
                            format_func=lambda x: "📧 邮件" if x == "email" else "💬 飞书",
                            key=f"edit_type_{edit_id}"
                        )
                        
                        if new_type == "email":
                            new_address = st.text_input(
                                "邮箱地址",
                                value=subscriber_to_edit["notification_address"],
                                key=f"edit_address_{edit_id}"
                            )
                            is_valid, error_msg = validate_email(new_address)
                        else:
                            new_address = st.text_input(
                                "飞书 Webhook URL",
                                value=subscriber_to_edit["notification_address"],
                                key=f"edit_address_{edit_id}"
                            )
                            is_valid, error_msg = validate_webhook_url(new_address)
                        
                        new_active = st.checkbox(
                            "启用订阅",
                            value=subscriber_to_edit["is_active"],
                            key=f"edit_active_{edit_id}"
                        )
                        
                        col_save, col_delete, col_cancel = st.columns(3)
                        with col_save:
                            save_clicked = st.form_submit_button("💾 保存", type="primary")
                        with col_delete:
                            delete_clicked = st.form_submit_button("🗑️ 删除", type="secondary")
                        with col_cancel:
                            cancel_clicked = st.form_submit_button("❌ 取消")
                        
                        if cancel_clicked:
                            st.rerun()
                        
                        if delete_clicked:
                            try:
                                db_repo.delete_subscriber(edit_id)
                                st.success(f"✅ 已删除订阅者 ID: {edit_id}")
                                st.rerun()
                            except Exception as e:
                                st.error(f"❌ 删除失败: {str(e)}")
                        
                        if save_clicked:
                            if not is_valid:
                                st.error(f"❌ {error_msg}")
                            else:
                                try:
                                    db_repo.update_subscriber(
                                        subscriber_id=edit_id,
                                        subscriber_name=new_name.strip() if new_name.strip() else None,
                                        notification_type=new_type if new_type != subscriber_to_edit["notification_type"] else None,
                                        notification_address=new_address.strip() if new_address.strip() != subscriber_to_edit["notification_address"] else None,
                                        is_active=new_active if new_active != subscriber_to_edit["is_active"] else None
                                    )
                                    st.success(f"✅ 已更新订阅者 ID: {edit_id}")
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"❌ 更新失败: {str(e)}")
                else:
                    st.info(f"ℹ️ 未找到 ID 为 {edit_id} 的订阅者")
            
            else:
                st.info("📭 暂无订阅者，请添加第一个订阅者。")
    
    except Exception as e:
        st.error(f"❌ 发生错误: {str(e)}")
        st.exception(e)
