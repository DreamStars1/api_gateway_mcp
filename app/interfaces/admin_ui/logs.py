"""日志管理页面。"""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from typing import Any

import streamlit as st

from app.application.use_cases.manage_logs import GetLogStatsUseCase, QueryLogsUseCase
from app.application.utils.datetime_display import format_beijing_iso_space
from app.domain.models.log_entry import LogCategory, LogEntry, LogStatus
from app.infrastructure.adapters.log_repo import SQLiteLogRepository
from app.interfaces.admin_ui.common import get_database_path


def _to_status_badge(status: LogStatus) -> str:
    if status == LogStatus.SUCCESS:
        return "🟢 success"
    if status == LogStatus.FAILED:
        return "🔴 failed"
    return "🟡 started"


def _to_dt_bounds(start_date: date | None, end_date: date | None) -> tuple[datetime | None, datetime | None]:
    started_after = (
        datetime.combine(start_date, time.min).replace(tzinfo=UTC).replace(tzinfo=None)
        if start_date
        else None
    )
    started_before = (
        datetime.combine(end_date, time.max).replace(tzinfo=UTC).replace(tzinfo=None) if end_date else None
    )
    return started_after, started_before


def _duration_seconds(log: LogEntry) -> float | None:
    if not log.finished_at:
        return None
    return max((log.finished_at - log.started_at).total_seconds(), 0.0)


def render_logs_page() -> None:
    """渲染日志管理页面。"""
    st.title("🧾 日志管理")

    repo = SQLiteLogRepository(get_database_path())
    query_uc = QueryLogsUseCase(repo)
    stats_uc = GetLogStatsUseCase(repo)

    col_filter_1, col_filter_2, col_filter_3 = st.columns(3)
    with col_filter_1:
        category_values = [c.value for c in LogCategory]
        selected_categories = st.multiselect(
            "日志分类",
            options=category_values,
            default=[],
            help="留空表示全部分类",
        )
    with col_filter_2:
        status_values = [s.value for s in LogStatus]
        selected_statuses = st.multiselect(
            "日志状态",
            options=status_values,
            default=[],
            help="留空表示全部状态",
        )
    with col_filter_3:
        name_keyword = st.text_input("日志名称（模糊匹配）", value="")

    col_filter_4, col_filter_5, col_filter_6 = st.columns([1, 1, 1])
    with col_filter_4:
        start_date = st.date_input("开始日期", value=None)
    with col_filter_5:
        end_date = st.date_input("结束日期", value=None)
    with col_filter_6:
        if st.button("刷新", use_container_width=True):
            st.rerun()

    started_after, started_before = _to_dt_bounds(
        start_date if isinstance(start_date, date) else None,
        end_date if isinstance(end_date, date) else None,
    )
    category_filter = LogCategory(selected_categories[0]) if len(selected_categories) == 1 else None
    statuses_filter = [LogStatus(s) for s in selected_statuses] if selected_statuses else None

    logs = query_uc.execute(
        category=category_filter,
        statuses=statuses_filter,
        started_after=started_after,
        started_before=started_before,
        limit=100,
    )
    if name_keyword.strip():
        keyword = name_keyword.strip().lower()
        logs = [log for log in logs if keyword in log.name.lower()]
    if selected_categories and len(selected_categories) > 1:
        picked = set(selected_categories)
        logs = [log for log in logs if log.category.value in picked]

    stats = stats_uc.execute(
        category=category_filter,
        statuses=statuses_filter,
        started_after=started_after,
        started_before=started_before,
    )
    if name_keyword.strip() or (selected_categories and len(selected_categories) > 1):
        derived = {
            "total": len(logs),
            "success_count": sum(1 for x in logs if x.status == LogStatus.SUCCESS),
            "failed_count": sum(1 for x in logs if x.status == LogStatus.FAILED),
            "started_count": sum(1 for x in logs if x.status == LogStatus.STARTED),
        }
        stats = derived

    s1, s2, s3, s4 = st.columns(4)
    s1.metric("总条数", stats["total"])
    s2.metric("成功", stats["success_count"])
    s3.metric("失败", stats["failed_count"])
    s4.metric("进行中", stats["started_count"])

    st.divider()

    for log in logs:
        started_text = format_beijing_iso_space(log.started_at) or "-"
        duration = _duration_seconds(log)
        duration_text = f"{duration:.2f}s" if duration is not None else "-"
        header = (
            f"{started_text} | {log.category.value} | {log.name} | "
            f"{_to_status_badge(log.status)} | {duration_text}"
        )
        with st.expander(header, expanded=False):
            st.write(f"**摘要**: {log.summary or '-'}")
            if log.error_message:
                st.error(log.error_message)
            if log.context is not None:
                st.write("**Context**")
                st.json(log.context)
            details: dict[str, Any] = {
                "id": log.id,
                "started_at": started_text,
                "finished_at": format_beijing_iso_space(log.finished_at) if log.finished_at else None,
                "category": log.category.value,
                "name": log.name,
                "status": log.status.value,
            }
            st.caption(str(details))

    if not logs:
        st.info("当前筛选条件下暂无日志。")
