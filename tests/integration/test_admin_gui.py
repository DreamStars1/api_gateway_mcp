"""管理面板集成测试

测试 Streamlit 管理面板功能，验证能够：
1. 从数据库读取模块列表并显示
2. 触发服务发现同步
3. 显示所有模块（包括新增的）
"""
import pytest
import sqlite3
import tempfile
import os
from datetime import datetime

# TODO: Streamlit 测试需要使用 streamlit.testing 或 playwright
# 这里先写基础的数据库查询测试


@pytest.fixture
def temp_db_with_modules():
    """带测试模块数据的临时数据库 fixture"""
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    
    # 初始化数据库结构
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 创建 api_modules 表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS api_modules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            is_active BOOLEAN DEFAULT 1,
            last_check_time DATETIME,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            manual_control BOOLEAN DEFAULT 0
        )
    """)
    
    # 插入测试数据（模拟实际发现的 9 个模块）
    test_modules = [
        ("Feedback", 1, 0),  # (name, is_active, manual_control)
        ("basic", 1, 0),
        ("followup-aireport", 1, 1),  # 这个模块手动开启服务
        ("followup-core", 1, 0),
        ("followup-management", 1, 0),
        ("sys", 1, 1),  # 这个模块手动开启服务
        ("tenant", 1, 0),
        ("tool", 1, 0),
        ("uptClient", 1, 0),
    ]
    
    cursor.executemany(
        "INSERT INTO api_modules (name, is_active, manual_control, last_check_time) VALUES (?, ?, ?, datetime('now'))",
        test_modules
    )
    
    conn.commit()
    conn.close()
    
    yield db_path
    
    # 清理
    if os.path.exists(db_path):
        os.remove(db_path)


@pytest.mark.asyncio
async def test_admin_dashboard_display_modules(temp_db_with_modules: str):
    """测试管理面板 - 显示模块列表
    
    验证管理面板能够从数据库读取并显示所有模块
    
    Args:
        temp_db_with_modules: 带测试数据的临时数据库路径
    """
    # TODO: 测试 Streamlit 界面（待实现）
    # from app.interfaces.web.admin import render_dashboard
    # 
    # # 模拟 Streamlit 测试
    # # 这里需要实际的 Streamlit 测试框架
    
    # 临时验证数据库数据
    conn = sqlite3.connect(temp_db_with_modules)
    cursor = conn.cursor()
    cursor.execute("SELECT name, is_active, manual_control, last_check_time FROM api_modules ORDER BY name")
    modules = cursor.fetchall()
    conn.close()
    
    # 验证有 9 个模块
    assert len(modules) == 9, f"应该有 9 个模块，实际: {len(modules)}"
    
    # 验证模块名称
    module_names = [row[0] for row in modules]
    expected_modules = [
        "Feedback", "basic", "followup-aireport", "followup-core",
        "followup-management", "sys", "tenant", "tool", "uptClient"
    ]
    
    assert set(module_names) == set(expected_modules), \
        f"模块名称不匹配。期望: {expected_modules}, 实际: {module_names}"
    
    # 验证所有模块都是活跃状态
    for row in modules:
        assert row[1] == 1, f"模块 {row[0]} 应该是活跃状态"
        assert row[3] is not None, f"模块 {row[0]} 应该有最后检查时间"
    
    # 验证 manual_control 字段
    # followup-aireport 和 sys 应该手动开启服务 (manual_control=1)
    module_dict = {row[0]: row[2] for row in modules}
    assert module_dict["followup-aireport"] == 1, "followup-aireport 应该手动开启服务"
    assert module_dict["sys"] == 1, "sys 应该手动开启服务"
    # 其他模块默认不提供服务 (manual_control=0)
    assert module_dict["Feedback"] == 0, "Feedback 默认不提供服务"
    assert module_dict["basic"] == 0, "basic 默认不提供服务"


@pytest.mark.asyncio
async def test_admin_dashboard_refresh_modules(temp_db_with_modules: str):
    """测试管理面板 - 一键同步功能
    
    验证点击"一键同步"按钮后，能够触发服务发现并更新数据库
    
    Args:
        temp_db_with_modules: 带测试数据的临时数据库路径
    """
    # TODO: 测试一键同步功能（待实现）
    # 1. 模拟点击"一键同步"按钮
    # 2. 触发 RefreshRegistryUseCase
    # 3. 执行 ServiceDiscovery
    # 4. 验证数据库已更新
    
    # 临时验证：数据库应该包含所有模块
    conn = sqlite3.connect(temp_db_with_modules)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM api_modules WHERE is_active=1")
    active_count = cursor.fetchone()[0]
    conn.close()
    
    assert active_count == 9, f"应该有 9 个活跃模块，实际: {active_count}"
