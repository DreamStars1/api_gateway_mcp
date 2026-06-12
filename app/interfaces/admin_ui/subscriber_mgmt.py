"""订阅者管理页面：全局订阅者档案与批量订阅。"""

from __future__ import annotations

import sqlite3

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

_SS_PENDING_DELETE = "subscriber_mgmt_pending_delete_id"
_SS_EXECUTE_DELETE = "subscriber_mgmt_execute_delete"
_SS_DELETE_OK_BANNER = "subscriber_mgmt_delete_ok_banner"
_SS_DELETE_ERR = "subscriber_mgmt_delete_err"


def _render_create_subscriber_form(db_repo: DatabaseRepository) -> None:
    """新建订阅者（仅档案，不绑定模块）。"""
    with st.expander("➕ 新建订阅者", expanded=False):
        with st.form("subscriber_mgmt_create"):
            name = st.text_input("姓名 *", key="sub_mgmt_new_name")
            ntype = st.selectbox(
                "通知方式 *",
                ["email", "feishu"],
                format_func=lambda x: "📧 邮件" if x == "email" else "💬 飞书",
                key="sub_mgmt_new_type",
            )
            addr = st.text_input("通知地址 *", key="sub_mgmt_new_addr")
            submitted = st.form_submit_button("创建", type="primary")
            if submitted:
                if not name or not name.strip():
                    st.error("姓名不能为空")
                else:
                    ok, err = (
                        validate_email(addr) if ntype == "email" else validate_webhook_url(addr)
                    )
                    if not ok:
                        st.error(err or "地址无效")
                    else:
                        try:
                            new_id = db_repo.create_subscriber(name.strip(), ntype, addr.strip())
                            st.success(f"已创建订阅者，ID={new_id}")
                            st.rerun()
                        except sqlite3.IntegrityError:
                            st.error("该通知地址已存在")
                        except Exception as e:  # noqa: BLE001
                            st.error(str(e))


def _render_bulk_subscribe_form(
    db_repo: DatabaseRepository,
    default_subscriber_id: int | None = None,
) -> None:
    """批量为订阅者勾选多个项目-模块组合。"""
    with st.expander("📦 批量添加订阅", expanded=default_subscriber_id is not None):
        if default_subscriber_id is not None:
            sub_row = db_repo.get_subscriber_by_id(default_subscriber_id)
            if sub_row:
                st.info(
                    f"当前为订阅者「{sub_row['name']}」批量添加订阅，也可在下方切换为其他订阅者。"
                )

        projects = db_repo.list_projects(include_inactive=False)
        project_names = [p["name"] for p in projects] if projects else [settings.default_project_name]
        get_all_uc = GetAllModulesUseCase(db_repo)

        all_sub = db_repo.list_subscribers(include_inactive=True)
        labels = ["（先新建订阅者）"] + [
            f"{r['id']} · {r['name']} ({r['notification_type']})" for r in all_sub
        ]
        default_ix = 0
        if default_subscriber_id is not None:
            for i, r in enumerate(all_sub):
                if r["id"] == default_subscriber_id:
                    default_ix = i + 1
                    break

        with st.form("bulk_subscribe_form"):
            pick = st.selectbox(
                "订阅者",
                options=labels,
                index=default_ix,
                key="bulk_pick_sub",
            )
            st.markdown("若选择「先新建」，请填写下方档案后再提交。")
            new_name = st.text_input("新建：姓名", key="bulk_new_name")
            new_type = st.selectbox(
                "新建：通知方式",
                ["email", "feishu"],
                key="bulk_new_type",
            )
            new_addr = st.text_input("新建：地址", key="bulk_new_addr")

            picked_projects = st.multiselect("项目（多选）", options=project_names, key="bulk_projects")

            module_options: list[str] = []
            for pn in picked_projects:
                mods = get_all_uc.execute(project_name=pn)
                for m in mods:
                    module_options.append(f"{pn}::{m.name}")

            if picked_projects and not module_options:
                st.warning("所选项目下暂无模块，请先在「模块管理」页面同步模块。")

            picked_modules = st.multiselect(
                "模块（多选，已按项目展开）",
                options=sorted(module_options),
                key="bulk_modules",
            )

            submitted = st.form_submit_button("提交批量订阅", type="primary")

            if submitted:
                targets: list[tuple[str, str]] = []
                for item in picked_modules:
                    if "::" in item:
                        pn, mn = item.split("::", 1)
                        targets.append((pn, mn))

                if not targets:
                    st.error("请至少选择一个模块")
                    return

                subscriber_id: int | None = None
                if pick == "（先新建订阅者）":
                    if not new_name or not new_name.strip():
                        st.error("新建时请填写姓名")
                        return
                    ok, err = (
                        validate_email(new_addr)
                        if new_type == "email"
                        else validate_webhook_url(new_addr)
                    )
                    if not ok:
                        st.error(err or "地址无效")
                        return
                    try:
                        subscriber_id = db_repo.create_subscriber(
                            new_name.strip(), new_type, new_addr.strip()
                        )
                    except sqlite3.IntegrityError:
                        st.error("该通知地址已存在，请在上方选择已有订阅者")
                        return
                else:
                    subscriber_id = int(pick.split("·", 1)[0].strip())

                assert subscriber_id is not None
                okc, skip = db_repo.bulk_add_subscriptions(subscriber_id, targets)
                st.success(f"批量完成：成功 {okc} 条，跳过重复 {skip} 条。")
                st.session_state["bulk_default_subscriber_id"] = None
                st.rerun()


def _render_subscriber_list(db_repo: DatabaseRepository) -> None:
    """全局订阅者列表：编辑、删除、查看订阅、批量入口。"""
    edit_key = "subscriber_mgmt_editing_subscriber_id"
    if edit_key not in st.session_state:
        st.session_state[edit_key] = None
    if _SS_PENDING_DELETE not in st.session_state:
        st.session_state[_SS_PENDING_DELETE] = None

    rows = db_repo.list_subscribers(include_inactive=True)
    if not rows:
        st.info("暂无订阅者，请使用下方表单创建。")
        return

    st.markdown("##### 订阅者列表")
    st.caption(
        "⚠️ 档案停用的订阅者不会收到任何变更通知，即使其订阅关系处于启用状态。"
    )

    for idx, r in enumerate(rows):
        sid = int(r["id"])
        if idx > 0:
            st.divider()
        with st.container():
            addr = str(r["notification_address"])
            addr_display = addr if len(addr) <= 44 else addr[:41] + "…"
            type_label = "📧 邮件" if r["notification_type"] == "email" else "💬 飞书"
            status_label = "档案启用" if r["is_active"] else "档案停用"

            info_col, b1, b2, b3, b4 = st.columns([4.2, 1, 1, 1.1, 1.1])
            with info_col:
                st.markdown(
                    f"**#{r['id']}** · **{r['name']}** · {type_label} · `{addr_display}` · "
                    f"已订阅 **{r['subscription_count']}** 个模块 · {status_label}"
                )
            with b1:
                if st.button("编辑", key=f"sm_edit_{sid}", use_container_width=True):
                    st.session_state[edit_key] = None if st.session_state[edit_key] == sid else sid
                    st.rerun()
            with b2:
                if st.button("删除", key=f"sm_del_{sid}", use_container_width=True):
                    st.session_state[_SS_PENDING_DELETE] = sid
            with b3:
                if st.button("查看订阅", key=f"sm_view_{sid}", use_container_width=True):
                    st.session_state["sm_show_rels_for"] = sid
                    st.rerun()
            with b4:
                if st.button("批量订阅", key=f"sm_bulk_{sid}", use_container_width=True):
                    st.session_state["bulk_default_subscriber_id"] = sid
                    st.rerun()

            if st.session_state.get(_SS_PENDING_DELETE) == sid:
                n = int(r["subscription_count"])
                st.warning(
                    f"该订阅者已订阅 {n} 个模块，删除后将同步移除所有订阅关系。是否确认？"
                )
                c_yes, c_no = st.columns(2)
                with c_yes:
                    if st.button("确认删除", key=f"sm_confirm_del_{sid}", type="primary"):
                        # 下一帧在 render_subscriber_mgmt_page 开头执行真实删除，避免
                        # 循环内直接删库与 Streamlit 重跑顺序冲突。
                        st.session_state[_SS_EXECUTE_DELETE] = sid
                with c_no:
                    if st.button("取消", key=f"sm_cancel_del_{sid}"):
                        st.session_state[_SS_PENDING_DELETE] = None

            if st.session_state[edit_key] == sid:
                sub = db_repo.get_subscriber_by_id(sid)
                if sub:
                    with st.form(f"sm_inline_{sid}"):
                        n = st.text_input("姓名", value=sub["name"], key=f"sm_name_{sid}")
                        nt = st.selectbox(
                            "通知方式",
                            ["email", "feishu"],
                            index=0 if sub["notification_type"] == "email" else 1,
                            key=f"sm_nt_{sid}",
                        )
                        addr = st.text_input("地址", value=sub["notification_address"], key=f"sm_ad_{sid}")
                        active = st.checkbox("启用", value=sub["is_active"], key=f"sm_ac_{sid}")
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
                                        sid, n.strip(), nt, addr.strip(), active
                                    )
                                    st.session_state[edit_key] = None
                                    st.success("已保存")
                                    st.rerun()
                                except sqlite3.IntegrityError:
                                    st.error("该通知地址已存在")
                                except Exception as e:  # noqa: BLE001
                                    st.error(str(e))

            if st.session_state.get("sm_show_rels_for") == sid:
                st.caption(f"订阅者 {r['name']} 当前的订阅关系：")
                rels = db_repo.list_subscriptions_by_subscriber(sid)
                if not rels:
                    st.caption("（无订阅关系）")
                else:
                    for rel in rels:
                        rc1, rc2 = st.columns([3, 1])
                        with rc1:
                            st.write(
                                f"`{rel['project_name']}` / `{rel['module_name']}` "
                                f"({'启用' if rel['is_active'] else '停用'})"
                            )
                        with rc2:
                            if st.button(
                                "移除此条",
                                key=f"sm_rm_rel_{sid}_{rel['subscription_id']}",
                            ):
                                db_repo.remove_subscription(rel["subscription_id"])
                                st.rerun()
                if st.button("关闭明细", key=f"sm_close_rels_{sid}"):
                    st.session_state["sm_show_rels_for"] = None
                    st.rerun()


def render_subscriber_mgmt_page() -> None:
    """订阅者管理入口。"""
    st.title("👤 订阅者管理")
    st.markdown("维护全局通知档案与跨模块批量订阅。")

    db_path = get_database_path()
    try:
        db_repo = DatabaseRepository(db_path=db_path)

        exec_sid = st.session_state.pop(_SS_EXECUTE_DELETE, None)
        if exec_sid is not None:
            try:
                db_repo.delete_subscriber(int(exec_sid))
                st.session_state[_SS_PENDING_DELETE] = None
                st.session_state[_SS_DELETE_OK_BANNER] = True
            except Exception as e:  # noqa: BLE001
                st.session_state[_SS_DELETE_ERR] = str(e)

        if st.session_state.pop(_SS_DELETE_OK_BANNER, False):
            st.success("已成功删除订阅者")

        err_msg = st.session_state.pop(_SS_DELETE_ERR, None)
        if err_msg:
            st.error(f"删除失败：{err_msg}")

        _render_subscriber_list(db_repo)
        st.divider()
        _render_create_subscriber_form(db_repo)
        default_id = st.session_state.get("bulk_default_subscriber_id")
        _render_bulk_subscribe_form(db_repo, default_subscriber_id=default_id)
    except Exception as e:  # noqa: BLE001
        st.error(f"错误: {e}")
        st.exception(e)
