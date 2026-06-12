"""订阅管理页面

管理各项目下 API 模块的变更通知订阅关系（基于 ``module_subscriptions``）。
"""

from __future__ import annotations

import sqlite3

import pandas as pd
import streamlit as st

from app.application.use_cases.get_all_modules import GetAllModulesUseCase
from app.infrastructure.adapters.database_repo import DatabaseRepository
from app.infrastructure.config import settings
from app.interfaces.admin_ui.common import (
    get_database_path,
    validate_email,
    validate_notification_address,
    validate_webhook_url,
)


def _render_module_subscriptions_tab(
    db_repo: DatabaseRepository,
    project_name: str,
    module_names: list[str],
) -> None:
    """按模块管理订阅关系：列表、移除、启用/停用、从已有订阅者添加或新建。"""
    st.markdown("### 按模块管理订阅")

    selected_module = st.selectbox(
        "选择模块", options=module_names, key="selected_module_subscriptions"
    )

    subs = db_repo.list_subscriptions_by_module(selected_module, project_name)

    if subs:
        st.markdown(f"#### {selected_module} 的订阅 ({len(subs)} 条)")

        df_data = []
        for s in subs:
            sub_st = "✅ 关系启用" if s["subscription_active"] else "❌ 关系停用"
            suber_st = "✅ 档案启用" if s["subscriber_active"] else "❌ 档案停用"
            df_data.append(
                {
                    "关系ID": s["subscription_id"],
                    "订阅者": s["subscriber_name"],
                    "通知方式": "📧 邮件"
                    if s["notification_type"] == "email"
                    else "💬 飞书",
                    "通知地址": s["notification_address"],
                    "关系状态": sub_st,
                    "档案状态": suber_st,
                }
            )
        st.dataframe(pd.DataFrame(df_data), use_container_width=True, hide_index=True)

        pending_rm_key = "subscriptions_pending_remove_rel_id"
        if pending_rm_key not in st.session_state:
            st.session_state[pending_rm_key] = None

        st.markdown("##### 单条操作")
        for s in subs:
            sid = s["subscription_id"]
            c1, c2, c3 = st.columns([2, 2, 2])
            with c1:
                st.caption(f"关系 #{sid} · {s['subscriber_name']}")
            with c2:
                if st.session_state.get(pending_rm_key) == sid:
                    st.warning("确认移除此订阅关系？")
                    rc1, rc2 = st.columns(2)
                    with rc1:
                        if st.button("确认移除", key=f"confirm_rm_{project_name}_{selected_module}_{sid}", type="primary"):
                            db_repo.remove_subscription(sid)
                            st.session_state[pending_rm_key] = None
                            st.success("已移除该订阅关系")
                            st.rerun()
                    with rc2:
                        if st.button("取消", key=f"cancel_rm_{project_name}_{selected_module}_{sid}"):
                            st.session_state[pending_rm_key] = None
                            st.rerun()
                else:
                    if st.button("移除订阅", key=f"remove_sub_{project_name}_{selected_module}_{sid}"):
                        st.session_state[pending_rm_key] = sid
                        st.rerun()
            with c3:
                toggle_label = "停用关系" if s["subscription_active"] else "启用关系"
                if st.button(
                    toggle_label,
                    key=f"toggle_sub_{project_name}_{selected_module}_{sid}",
                ):
                    db_repo.set_subscription_active(sid, not s["subscription_active"])
                    st.rerun()
    else:
        st.info(f"📭 模块 {selected_module} 暂无订阅关系")

    st.divider()
    st.markdown("#### 添加订阅者到此模块")

    all_sub = db_repo.list_subscribers(include_inactive=True)
    if not all_sub:
        st.info("系统中尚无订阅者档案，请先前往「订阅者管理」页面创建订阅者。")
        return

    choice_labels = ["➕ 新建订阅者…"] + [
        f"{r['id']} · {r['name']} ({r['notification_type']})" for r in all_sub
    ]
    pick = st.selectbox("选择已有订阅者或新建", options=choice_labels, key="pick_sub_for_module")

    if pick.startswith("➕"):
        with st.form(f"create_and_bind_{selected_module}_{project_name}"):
            name = st.text_input("订阅者姓名 *", key=f"new_name_mod_{selected_module}")
            ntype = st.selectbox(
                "通知方式 *",
                options=["email", "feishu"],
                format_func=lambda x: "📧 邮件" if x == "email" else "💬 飞书",
                key=f"new_type_mod_{selected_module}",
            )
            addr = st.text_input(
                "通知地址 *",
                key=f"new_addr_mod_{selected_module}",
            )
            ok, err = (
                validate_email(addr) if ntype == "email" else validate_webhook_url(addr)
            )
            submitted = st.form_submit_button("创建并订阅", type="primary")
            if submitted:
                if not name or not name.strip():
                    st.error("订阅者姓名不能为空")
                elif not ok:
                    st.error(err or "地址无效")
                else:
                    try:
                        new_id = db_repo.create_subscriber(
                            name.strip(), ntype, addr.strip()
                        )
                        db_repo.add_subscription(new_id, project_name, selected_module)
                        st.success("已创建订阅者并添加订阅关系")
                        st.rerun()
                    except sqlite3.IntegrityError:
                        st.error("该通知地址已存在，请从上方选择已有订阅者")
                    except Exception as e:  # noqa: BLE001
                        st.error(f"操作失败: {e}")
    else:
        # parse id from "123 · name..."
        subscriber_id = int(pick.split("·", 1)[0].strip())
        if st.button("将此订阅者关联到当前模块", key=f"bind_existing_{selected_module}_{subscriber_id}"):
            try:
                db_repo.add_subscription(subscriber_id, project_name, selected_module)
                st.success("已添加订阅关系")
                st.rerun()
            except sqlite3.IntegrityError:
                st.warning("该订阅者已订阅此模块")
            except Exception as e:  # noqa: BLE001
                st.error(f"操作失败: {e}")


def _render_all_subscribers_tab(
    db_repo: DatabaseRepository,
    project_name: str,
    module_names: list[str],
) -> None:
    """当前项目下全部订阅关系汇总，支持订阅者档案内联编辑。"""
    st.markdown("### 当前项目下的订阅关系")

    rows = db_repo.list_subscriptions_by_project(project_name)

    edit_key = "subscriptions_editing_subscriber_id"
    if edit_key not in st.session_state:
        st.session_state[edit_key] = None

    if not rows:
        st.info("📭 当前项目暂无订阅关系")
        return

    filter_mod = st.selectbox(
        "筛选模块",
        options=["全部"] + module_names,
        key="subscriptions_filter_module",
    )
    filter_status = st.selectbox(
        "筛选关系状态",
        options=["全部", "关系启用", "关系停用"],
        key="subscriptions_filter_status",
    )

    filtered = rows
    if filter_mod != "全部":
        filtered = [r for r in filtered if r["module_name"] == filter_mod]
    if filter_status == "关系启用":
        filtered = [r for r in filtered if r["subscription_active"]]
    elif filter_status == "关系停用":
        filtered = [r for r in filtered if not r["subscription_active"]]

    if not filtered:
        st.info("没有符合筛选条件的订阅关系，请调整筛选项。")
        return

    st.markdown(f"#### 共 {len(filtered)} 条（筛选后）")

    df_data = []
    for r in filtered:
        df_data.append(
            {
                "模块": r["module_name"],
                "订阅者": r["subscriber_name"],
                "通知方式": r["notification_type"],
                "通知地址": r["notification_address"],
                "关系启用": "是" if r["subscription_active"] else "否",
                "档案启用": "是" if r["subscriber_active"] else "否",
                "关系ID": r["subscription_id"],
            }
        )
    st.dataframe(pd.DataFrame(df_data), use_container_width=True, hide_index=True)

    st.markdown("##### 行内操作（订阅者档案 / 单条关系）")
    for r in filtered:
        sub_id = r["subscriber_id"]
        rel_id = r["subscription_id"]
        with st.expander(f"{r['module_name']} · {r['subscriber_name']} (#{rel_id})"):
            st.caption("修改档案信息将影响该订阅者在所有项目中的通知方式。")
            c1, c2 = st.columns(2)
            with c1:
                if st.button("编辑档案", key=f"edit_prof_{rel_id}"):
                    st.session_state[edit_key] = (
                        None if st.session_state[edit_key] == sub_id else sub_id
                    )
                    st.rerun()
            with c2:
                if st.button("移除此模块订阅", key=f"rm_rel_{rel_id}"):
                    db_repo.remove_subscription(rel_id)
                    st.success("已移除")
                    st.rerun()

            if st.session_state[edit_key] == sub_id:
                sub = db_repo.get_subscriber_by_id(sub_id)
                if sub:
                    with st.form(f"inline_edit_sub_{sub_id}"):
                        n = st.text_input("姓名", value=sub["name"], key=f"iname_{sub_id}")
                        nt = st.selectbox(
                            "通知方式",
                            ["email", "feishu"],
                            index=0 if sub["notification_type"] == "email" else 1,
                            key=f"itype_{sub_id}",
                        )
                        addr = st.text_input(
                            "地址",
                            value=sub["notification_address"],
                            key=f"iaddr_{sub_id}",
                        )
                        active = st.checkbox("档案启用", value=sub["is_active"], key=f"iact_{sub_id}")
                        save = st.form_submit_button("保存")
                        cancel = st.form_submit_button("取消")
                        if cancel:
                            st.session_state[edit_key] = None
                            st.rerun()
                        if save:
                            ok, err = validate_notification_address(nt, addr)
                            if not ok:
                                st.error(err or "校验失败")
                            else:
                                try:
                                    db_repo.update_subscriber(
                                        sub_id, n.strip(), nt, addr.strip(), active
                                    )
                                    st.session_state[edit_key] = None
                                    st.success("已更新")
                                    st.rerun()
                                except sqlite3.IntegrityError:
                                    st.error("该通知地址已存在")
                                except Exception as e:  # noqa: BLE001
                                    st.error(str(e))


def render_subscriptions_page() -> None:
    """渲染订阅管理页面（按模块 / 项目汇总）。"""
    st.title("📧 订阅管理")
    st.markdown("管理各项目下「模块 ↔ 订阅者」关系；订阅者档案请在「订阅者管理」维护。")

    db_path = get_database_path()

    try:
        db_repo = DatabaseRepository(db_path=db_path)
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
            key="selected_project_subscriptions",
            help="订阅数据按项目隔离（module_subscriptions.project_name）",
        )
        get_all_uc = GetAllModulesUseCase(db_repo)
        modules = get_all_uc.execute(project_name=selected_project)
        module_names = [m.name for m in modules] if modules else []

        if not module_names:
            st.warning("⚠️ 暂无模块数据，请先在「模块管理」同步模块。")
            return

        tab1, tab2 = st.tabs(["📋 按模块管理", "👥 本项目订阅汇总"])

        with tab1:
            _render_module_subscriptions_tab(db_repo, selected_project, module_names)

        with tab2:
            _render_all_subscribers_tab(db_repo, selected_project, module_names)

    except Exception as e:  # noqa: BLE001
        st.error(f"❌ 发生错误: {e}")
        st.exception(e)
