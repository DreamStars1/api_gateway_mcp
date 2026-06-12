"""管理界面主入口

Streamlit 应用主入口，提供模块管理和订阅管理功能。
"""

import streamlit as st

from app.interfaces.admin_ui.logs import render_logs_page
from app.interfaces.admin_ui.modules import render_modules_page
from app.interfaces.admin_ui.subscriber_mgmt import render_subscriber_mgmt_page
from app.interfaces.admin_ui.subscriptions import render_subscriptions_page
from app.interfaces.admin_ui.tasks import render_tasks_page


def main():
    """主函数

    配置 Streamlit 页面并渲染模块管理页面。
    """
    # 页面配置
    st.set_page_config(
        page_title="API Gateway 管理面板",
        page_icon="🚀",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # 侧边栏
    with st.sidebar:
        st.title("🚀 API Gateway")
        st.markdown("---")
        st.markdown("### 导航")

        # 页面选择
        page = st.radio(
            "选择页面",
            ["模块管理", "订阅者管理", "订阅管理", "定时任务", "日志管理"],
            label_visibility="collapsed",
        )

        st.markdown("---")
        st.markdown("### 关于")
        st.info("API Gateway MCP Server 管理面板\n\n用于管理和监控 API 模块状态。")

    # 主内容区域
    if page == "模块管理":
        render_modules_page()
    elif page == "订阅者管理":
        render_subscriber_mgmt_page()
    elif page == "订阅管理":
        render_subscriptions_page()
    elif page == "定时任务":
        render_tasks_page()
    elif page == "日志管理":
        render_logs_page()
    else:
        st.warning("页面未实现")


if __name__ == "__main__":
    main()
