"""ServiceDiscovery 集成测试

测试服务发现功能，验证能够：
1. 从 /swagger-resources 获取 API Group 列表
2. 识别新增/删除的模块
3. 同步更新到数据库
"""
import json
from pathlib import Path
from typing import List, Dict, Any
import pytest
import respx
from httpx import Response
import sqlite3
import tempfile
import os

# 测试数据路径
FIXTURES_DIR = Path(__file__).parent / "fixtures"
SWAGGER_RESOURCES = FIXTURES_DIR / "swagger_resources.json"


def load_swagger_resources() -> List[Dict[str, Any]]:
    """加载 /swagger-resources 测试数据
    
    Returns:
        List[Dict[str, Any]]: API Group 列表
    """
    with open(SWAGGER_RESOURCES, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def swagger_resources() -> List[Dict[str, Any]]:
    """/swagger-resources 测试数据 fixture"""
    return load_swagger_resources()


@pytest.fixture
def base_url() -> str:
    """测试用的基础 URL"""
    return "http://localhost:8080"


@pytest.fixture
def temp_db():
    """临时 SQLite 数据库 fixture"""
    # 创建临时数据库文件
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
    
    conn.commit()
    conn.close()
    
    yield db_path
    
    # 清理
    if os.path.exists(db_path):
        os.remove(db_path)


@pytest.mark.asyncio
@respx.mock
async def test_discover_modules(swagger_resources: List[Dict[str, Any]], base_url: str, temp_db: str):
    """测试服务发现 - 识别并同步模块
    
    验证 ServiceDiscovery 能够：
    1. 从 /swagger-resources 获取 API Group 列表
    2. 识别所有模块（9 个模块）
    3. 同步到数据库 api_modules 表
    
    Args:
        swagger_resources: /swagger-resources 测试数据
        base_url: 基础 URL
        temp_db: 临时数据库路径
    """
    # Mock HTTP 请求返回 /swagger-resources
    respx.get(f"{base_url}/swagger-resources").mock(
        return_value=Response(
            200,
            json=swagger_resources,
            headers={"Content-Type": "application/json"}
        )
    )
    
    # 实例化 ServiceDiscovery
    from app.infrastructure.adapters.service_discovery import ServiceDiscovery
    from app.infrastructure.adapters.database_repo import DatabaseRepository
    
    db_repo = DatabaseRepository(db_path=temp_db)
    discovery = ServiceDiscovery(base_url=base_url, db_repo=db_repo)
    
    # 执行服务发现
    await discovery.discover_and_sync()
    assert len(swagger_resources) == 9, f"应该有 9 个模块，实际: {len(swagger_resources)}"
    
    # 验证模块名称
    module_names = [item["name"] for item in swagger_resources]
    expected_modules = [
        "Feedback", "basic", "followup-aireport", "followup-core",
        "followup-management", "sys", "tenant", "tool", "uptClient"
    ]
    
    assert set(module_names) == set(expected_modules), \
        f"模块名称不匹配。期望: {expected_modules}, 实际: {module_names}"
    
    # 验证每个模块都有 location
    for item in swagger_resources:
        assert "name" in item, f"模块缺少 name 字段: {item}"
        assert "location" in item, f"模块缺少 location 字段: {item}"
        assert item["location"].startswith("/v2/api-docs?group="), \
            f"location 格式不正确: {item['location']}"
    
    # 验证数据库中的模块
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()
    cursor.execute("SELECT name, is_active, manual_control FROM api_modules")
    db_modules = {row[0]: (row[1], row[2]) for row in cursor.fetchall()}
    conn.close()
    
    assert len(db_modules) == 9, f"数据库中应该有 9 个模块，实际: {len(db_modules)}"
    for name in expected_modules:
        assert name in db_modules, f"模块 {name} 应该在数据库中"
        is_active, manual_control = db_modules[name]
        assert is_active == 1, f"模块 {name} 应该是活跃状态"
        assert manual_control == 0, f"模块 {name} 的 manual_control 应该默认为 0"


@pytest.mark.asyncio
@respx.mock
async def test_discover_new_modules(swagger_resources: List[Dict[str, Any]], base_url: str, temp_db: str):
    """测试服务发现 - 识别新增模块
    
    场景：
    1. 数据库中已有 3 个模块
    2. /swagger-resources 返回 9 个模块
    3. 应该识别出 6 个新增模块并插入数据库
    
    Args:
        swagger_resources: /swagger-resources 测试数据
        base_url: 基础 URL
        temp_db: 临时数据库路径
    """
    # 预先插入 3 个模块到数据库
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()
    cursor.executemany(
        "INSERT INTO api_modules (name, is_active) VALUES (?, ?)",
        [("Feedback", 1), ("basic", 1), ("sys", 1)]
    )
    conn.commit()
    conn.close()
    
    # Mock HTTP 请求
    respx.get(f"{base_url}/swagger-resources").mock(
        return_value=Response(
            200,
            json=swagger_resources,
            headers={"Content-Type": "application/json"}
        )
    )
    
    # 执行服务发现
    from app.infrastructure.adapters.service_discovery import ServiceDiscovery
    from app.infrastructure.adapters.database_repo import DatabaseRepository
    
    db_repo = DatabaseRepository(db_path=temp_db)
    discovery = ServiceDiscovery(base_url=base_url, db_repo=db_repo)
    await discovery.discover_and_sync()
    
    # 验证数据库中的模块
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()
    cursor.execute("SELECT name, manual_control FROM api_modules")
    db_modules = {row[0]: row[1] for row in cursor.fetchall()}
    conn.close()
    
    assert len(db_modules) == 9, f"数据库中应该有 9 个模块，实际: {len(db_modules)}"
    
    # 验证新增的模块
    new_modules = {"followup-aireport", "followup-core", "followup-management", 
                   "tenant", "tool", "uptClient"}
    for name in new_modules:
        assert name in db_modules, f"新增模块 {name} 应该在数据库中"
        # 关键断言：新发现的模块 manual_control 必须默认为 0
        assert db_modules[name] == 0, f"新增模块 {name} 的 manual_control 应该默认为 0，实际: {db_modules[name]}"


@pytest.mark.asyncio
@respx.mock
async def test_discover_removed_modules(swagger_resources: List[Dict[str, Any]], base_url: str, temp_db: str):
    """测试服务发现 - 识别删除的模块
    
    场景：
    1. 数据库中已有 10 个模块（包含一个已删除的 "old-module"）
    2. /swagger-resources 返回 9 个模块（不包含 "old-module"）
    3. 应该将 "old-module" 标记为不活跃 (is_active=0)
    
    Args:
        swagger_resources: /swagger-resources 测试数据
        base_url: 基础 URL
        temp_db: 临时数据库路径
    """
    # 预先插入 10 个模块（包含一个已删除的）
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()
    all_modules = [item["name"] for item in swagger_resources] + ["old-module"]
    cursor.executemany(
        "INSERT INTO api_modules (name, is_active) VALUES (?, ?)",
        [(name, 1) for name in all_modules]
    )
    conn.commit()
    conn.close()
    
    # Mock HTTP 请求（不包含 old-module）
    respx.get(f"{base_url}/swagger-resources").mock(
        return_value=Response(
            200,
            json=swagger_resources,
            headers={"Content-Type": "application/json"}
        )
    )
    
    # 执行服务发现
    from app.infrastructure.adapters.service_discovery import ServiceDiscovery
    from app.infrastructure.adapters.database_repo import DatabaseRepository
    
    db_repo = DatabaseRepository(db_path=temp_db)
    discovery = ServiceDiscovery(base_url=base_url, db_repo=db_repo)
    await discovery.discover_and_sync()
    
    # 验证 old-module 被标记为不活跃
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()
    cursor.execute("SELECT name, is_active FROM api_modules WHERE name='old-module'")
    result = cursor.fetchone()
    conn.close()
    
    assert result is not None, "old-module 应该还在数据库中"
    assert result[1] == 0, "old-module 应该被标记为不活跃 (is_active=0)"


@pytest.mark.asyncio
async def test_list_modules_from_db(temp_db: str):
    """测试从数据库读取模块列表（MCP 用例测试）
    
    验证 ListModulesUseCase 能够从数据库读取模块列表
    关键：只返回 is_active=1 AND manual_control=1 的模块
    
    Args:
        temp_db: 临时数据库路径
    """
    # 预先插入测试数据，显式设置 manual_control 值
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()
    cursor.executemany(
        "INSERT INTO api_modules (name, is_active, manual_control, last_check_time) VALUES (?, ?, ?, datetime('now'))",
        [
            ("Feedback", 1, 1),  # 活跃且提供服务
            ("basic", 1, 1),  # 活跃且提供服务
            ("followup-aireport", 1, 0),  # 活跃但不提供服务（manual_control=0）
            ("followup-core", 1, 1),  # 活跃且提供服务
            ("old-module", 0, 1),  # 不活跃的模块（即使 manual_control=1 也不应该返回）
            ("disabled-module", 1, 0),  # 活跃但不提供服务
        ]
    )
    conn.commit()
    conn.close()
    
    # 测试 ListModulesUseCase
    from app.application.use_cases.list_modules import ListModulesUseCase
    from app.infrastructure.adapters.database_repo import DatabaseRepository
    
    db_repo = DatabaseRepository(db_path=temp_db)
    use_case = ListModulesUseCase(db_repo=db_repo)
    
    modules = await use_case.execute()
    
    # 验证结果：只返回 is_active=1 AND manual_control=1 的模块
    assert len(modules) == 3, f"应该返回 3 个模块（Feedback, basic, followup-core），实际: {len(modules)}"
    module_names = [m.name for m in modules]
    
    # 应该返回的模块（活跃且提供服务）
    assert "Feedback" in module_names, "Feedback 应该返回（活跃且提供服务）"
    assert "basic" in module_names, "basic 应该返回（活跃且提供服务）"
    assert "followup-core" in module_names, "followup-core 应该返回（活跃且提供服务）"
    
    # 不应该返回的模块
    assert "followup-aireport" not in module_names, "followup-aireport 不应该返回（manual_control=0）"
    assert "old-module" not in module_names, "old-module 不应该返回（is_active=0）"
    assert "disabled-module" not in module_names, "disabled-module 不应该返回（manual_control=0）"
    
    # 临时验证数据库数据（用于调试）
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()
    cursor.execute("SELECT name, is_active, manual_control FROM api_modules")
    db_modules = {row[0]: (row[1], row[2]) for row in cursor.fetchall()}
    conn.close()
    
    # 验证数据准备正确
    assert len(db_modules) == 6, f"数据库中应该有 6 个模块，实际: {len(db_modules)}"
    
    # 验证应该返回的模块（is_active=1 AND manual_control=1）
    should_return = ["Feedback", "basic", "followup-core"]
    for name in should_return:
        is_active, manual_control = db_modules[name]
        assert is_active == 1, f"模块 {name} 应该是活跃状态"
        assert manual_control == 1, f"模块 {name} 应该提供服务"
    
    # 验证不应该返回的模块
    should_not_return = {
        "followup-aireport": (1, 0),  # 活跃但不提供服务
        "old-module": (0, 1),  # 不活跃
        "disabled-module": (1, 0),  # 活跃但不提供服务
    }
    for name, (expected_active, expected_control) in should_not_return.items():
        is_active, manual_control = db_modules[name]
        assert is_active == expected_active, f"模块 {name} 的 is_active 应该是 {expected_active}"
        assert manual_control == expected_control, f"模块 {name} 的 manual_control 应该是 {expected_control}"
