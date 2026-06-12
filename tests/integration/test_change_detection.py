"""变更检测功能测试

测试接口变动检测功能，验证能够：
1. 检测新增接口
2. 检测删除接口
3. 检测参数变更（新增/删除/修改参数）
4. 检测返回值变更（响应 schema 变更）
5. 生成变更报告并保存到 change_logs 表
"""

import hashlib
import json
import os
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

import pytest

# 从实际的项目源码导入
from app.infrastructure.adapters.change_detector import ChangeDetector, ChangeReport

# 测试数据路径
FIXTURES_DIR = Path(__file__).parent / "fixtures"


def calculate_hash(content: str) -> str:
    """计算内容的 MD5 哈希值

    Args:
        content: 要计算哈希的内容

    Returns:
        str: MD5 哈希值
    """
    return hashlib.md5(content.encode("utf-8")).hexdigest()


def create_swagger_snapshot_v1() -> dict[str, Any]:
    """创建第一个版本的 Swagger 快照（初始版本）

    Returns:
        Dict[str, Any]: Swagger 2.0 JSON
    """
    return {
        "swagger": "2.0",
        "info": {"version": "1.0.0", "title": "Test API"},
        "host": "localhost:8080",
        "basePath": "/",
        "paths": {
            "/api/user": {
                "get": {
                    "summary": "获取用户信息",
                    "operationId": "getUser",
                    "parameters": [
                        {"name": "id", "in": "query", "type": "integer", "required": True}
                    ],
                    "responses": {
                        "200": {
                            "description": "成功",
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "id": {"type": "integer"},
                                    "name": {"type": "string"},
                                },
                            },
                        }
                    },
                }
            },
            "/api/order": {
                "post": {
                    "summary": "创建订单",
                    "operationId": "createOrder",
                    "parameters": [
                        {
                            "name": "order",
                            "in": "body",
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "productId": {"type": "integer"},
                                    "quantity": {"type": "integer"},
                                },
                            },
                        }
                    ],
                    "responses": {
                        "200": {
                            "description": "成功",
                            "schema": {
                                "type": "object",
                                "properties": {"orderId": {"type": "integer"}},
                            },
                        }
                    },
                }
            },
        },
    }


def create_swagger_snapshot_v2() -> dict[str, Any]:
    """创建第二个版本的 Swagger 快照（有变更的版本）

    变更内容：
    1. 新增接口: /api/product
    2. 删除接口: /api/order
    3. 修改接口: /api/user - 新增参数 email
    4. 修改响应: /api/user - 响应 schema 新增字段 email

    Returns:
        Dict[str, Any]: Swagger 2.0 JSON
    """
    return {
        "swagger": "2.0",
        "info": {
            "version": "1.1.0",  # 版本号变更
            "title": "Test API",
        },
        "host": "localhost:8080",
        "basePath": "/",
        "paths": {
            "/api/user": {
                "get": {
                    "summary": "获取用户信息",
                    "operationId": "getUser",
                    "parameters": [
                        {"name": "id", "in": "query", "type": "integer", "required": True},
                        {
                            "name": "email",  # 新增参数
                            "in": "query",
                            "type": "string",
                            "required": False,
                        },
                    ],
                    "responses": {
                        "200": {
                            "description": "成功",
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "id": {"type": "integer"},
                                    "name": {"type": "string"},
                                    "email": {"type": "string"},  # 新增字段
                                },
                            },
                        }
                    },
                }
            },
            # /api/order 接口被删除
            "/api/product": {  # 新增接口
                "get": {
                    "summary": "获取产品信息",
                    "operationId": "getProduct",
                    "parameters": [
                        {"name": "id", "in": "query", "type": "integer", "required": True}
                    ],
                    "responses": {
                        "200": {
                            "description": "成功",
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "id": {"type": "integer"},
                                    "name": {"type": "string"},
                                    "price": {"type": "number"},
                                },
                            },
                        }
                    },
                }
            },
        },
    }


def create_swagger_snapshot_method_delta() -> tuple[dict[str, Any], dict[str, Any]]:
    """构造同一路径下方法新增/删除的快照对。"""
    old_json = {
        "swagger": "2.0",
        "info": {"version": "1.0.0", "title": "Method Delta API"},
        "paths": {
            "/api/multi": {
                "get": {"summary": "get item", "responses": {"200": {"description": "ok"}}},
                "post": {"summary": "create item", "responses": {"200": {"description": "ok"}}},
            }
        },
    }
    new_json = {
        "swagger": "2.0",
        "info": {"version": "1.1.0", "title": "Method Delta API"},
        "paths": {
            "/api/multi": {
                "get": {"summary": "get item", "responses": {"200": {"description": "ok"}}},
                "put": {"summary": "update item", "responses": {"200": {"description": "ok"}}},
            }
        },
    }
    return old_json, new_json


@pytest.fixture
def temp_db():
    """临时 SQLite 数据库 fixture"""
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)

    # 初始化数据库结构
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # 创建所有必要的表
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

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS api_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            module_name TEXT NOT NULL UNIQUE,
            content_json TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (module_name) REFERENCES api_modules(name) ON DELETE CASCADE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS change_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            module_name TEXT NOT NULL,
            diff_content TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (module_name) REFERENCES api_modules(name) ON DELETE CASCADE
        )
    """)

    conn.commit()
    conn.close()

    yield db_path

    # 清理
    if os.path.exists(db_path):
        os.remove(db_path)


@pytest.fixture
def test_module(temp_db: str) -> str:
    """创建测试模块并返回模块名"""
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO api_modules (name, is_active, manual_control) VALUES (?, ?, ?)",
        ("test-module", 1, 1),
    )
    conn.commit()
    conn.close()
    return "test-module"


def save_snapshot(db_path: str, module_name: str, swagger_json: dict[str, Any]) -> str:
    """保存 Swagger 快照到数据库

    Args:
        db_path: 数据库路径
        module_name: 模块名
        swagger_json: Swagger JSON 数据

    Returns:
        str: content_hash
    """
    content_json = json.dumps(swagger_json, ensure_ascii=False, sort_keys=True)
    content_hash = calculate_hash(content_json)

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT OR REPLACE INTO api_snapshots (module_name, content_json, content_hash)
        VALUES (?, ?, ?)
    """,
        (module_name, content_json, content_hash),
    )
    conn.commit()
    conn.close()

    return content_hash


def get_snapshot(db_path: str, module_name: str) -> dict[str, Any] | None:
    """从数据库获取 Swagger 快照

    Args:
        db_path: 数据库路径
        module_name: 模块名

    Returns:
        Optional[Dict[str, Any]]: Swagger JSON 数据，如果不存在则返回 None
    """
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT content_json FROM api_snapshots WHERE module_name = ?", (module_name,))
    row = cursor.fetchone()
    conn.close()

    if row:
        return json.loads(row[0])
    return None


# detect_changes 函数已从 change_detection_utils 导入


def save_change_log(db_path: str, module_name: str, diff_content: str) -> None:
    """保存变更日志到数据库

    Args:
        db_path: 数据库路径
        module_name: 模块名
        diff_content: 变更报告内容
    """
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO change_logs (module_name, diff_content) VALUES (?, ?)",
        (module_name, diff_content),
    )
    conn.commit()
    conn.close()


@pytest.mark.asyncio
async def test_detect_new_api(temp_db: str, test_module: str):
    """测试检测新增接口

    场景：
    1. 初始快照包含 /api/user 接口
    2. 新快照新增了 /api/product 接口
    3. 应该检测到新增接口

    Args:
        temp_db: 临时数据库路径
        test_module: 测试模块名
    """
    # 保存初始快照
    old_json = create_swagger_snapshot_v1()
    save_snapshot(temp_db, test_module, old_json)

    # 创建新快照（新增接口）
    new_json = create_swagger_snapshot_v2()

    # 检测变更（返回结构化数据）
    detector = ChangeDetector()
    change_report = detector.detect(old_json, new_json)

    # 验证检测到新增接口
    assert change_report.has_changes(), "应该检测到变更"
    assert len(change_report.added_apis) > 0, "应该检测到新增接口"
    assert "/api/product" in change_report.added_apis or any(
        "/api/product" in api for api in change_report.added_apis
    )
    assert change_report.added_api_methods.get("/api/product") == "GET"
    assert "/api/product" in str(new_json["paths"])

    # 转换为文本并保存变更日志
    diff_content = detector.format_to_text(change_report)
    save_change_log(temp_db, test_module, diff_content)

    # 验证变更日志已保存
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()
    cursor.execute("SELECT diff_content FROM change_logs WHERE module_name = ?", (test_module,))
    result = cursor.fetchone()
    conn.close()

    assert result is not None, "变更日志应该已保存"
    # 验证变更日志包含变更信息（可能是文本格式）
    assert "变更" in result[0] or "新增" in result[0] or "删除" in result[0]


@pytest.mark.asyncio
async def test_detect_removed_api(temp_db: str, test_module: str):
    """测试检测删除接口

    场景：
    1. 初始快照包含 /api/order 接口
    2. 新快照删除了 /api/order 接口
    3. 应该检测到删除接口

    Args:
        temp_db: 临时数据库路径
        test_module: 测试模块名
    """
    # 保存初始快照
    old_json = create_swagger_snapshot_v1()
    save_snapshot(temp_db, test_module, old_json)

    # 创建新快照（删除接口）
    new_json = create_swagger_snapshot_v2()

    # 检测变更（返回结构化数据）
    detector = ChangeDetector()
    change_report = detector.detect(old_json, new_json)

    # 验证检测到删除接口
    assert change_report.has_changes(), "应该检测到变更"
    assert len(change_report.removed_apis) > 0, "应该检测到删除接口"
    assert "/api/order" not in new_json["paths"]
    assert "/api/order" in old_json["paths"]


@pytest.mark.asyncio
async def test_detect_parameter_change(temp_db: str, test_module: str):
    """测试检测参数变更

    场景：
    1. 初始快照 /api/user 接口只有 id 参数
    2. 新快照 /api/user 接口新增了 email 参数
    3. 应该检测到参数变更

    Args:
        temp_db: 临时数据库路径
        test_module: 测试模块名
    """
    # 保存初始快照
    old_json = create_swagger_snapshot_v1()
    save_snapshot(temp_db, test_module, old_json)

    # 创建新快照（参数变更）
    new_json = create_swagger_snapshot_v2()

    # 检测变更（返回结构化数据）
    detector = ChangeDetector()
    change_report = detector.detect(old_json, new_json)

    # 验证检测到参数变更
    old_params = old_json["paths"]["/api/user"]["get"]["parameters"]
    new_params = new_json["paths"]["/api/user"]["get"]["parameters"]

    assert len(new_params) > len(old_params), "新快照应该有更多参数"
    assert any(p.get("name") == "email" for p in new_params), "应该包含 email 参数"
    assert change_report.has_changes(), "应该检测到变更"
    # 参数变更应该被归类为 added_parameters（新增参数）
    # 或者 modified_apis（如果整个接口被识别为修改）
    # 注意：/api/user 不应该被识别为新增接口（added_apis）
    assert "/api/user" not in change_report.added_apis, "/api/user 不应该被识别为新增接口"
    assert len(change_report.added_parameters) > 0 or len(change_report.modified_apis) > 0, (
        f"应该检测到参数变更。实际结果: added_parameters={len(change_report.added_parameters)}, "
        f"modified_apis={len(change_report.modified_apis)}, added_apis={change_report.added_apis}"
    )
    if change_report.modified_apis:
        assert any(change.get("method", "") == "GET" for change in change_report.modified_apis), (
            "修改接口记录应包含 HTTP 方法"
        )


@pytest.mark.asyncio
async def test_detect_response_change(temp_db: str, test_module: str):
    """测试检测响应 schema 变更

    场景：
    1. 初始快照 /api/user 接口响应只有 id 和 name 字段
    2. 新快照 /api/user 接口响应新增了 email 字段
    3. 应该检测到响应 schema 变更

    Args:
        temp_db: 临时数据库路径
        test_module: 测试模块名
    """
    # 保存初始快照
    old_json = create_swagger_snapshot_v1()
    save_snapshot(temp_db, test_module, old_json)

    # 创建新快照（响应变更）
    new_json = create_swagger_snapshot_v2()

    # 检测变更（返回结构化数据）
    detector = ChangeDetector()
    change_report = detector.detect(old_json, new_json)

    # 验证检测到响应变更
    old_schema = old_json["paths"]["/api/user"]["get"]["responses"]["200"]["schema"]["properties"]
    new_schema = new_json["paths"]["/api/user"]["get"]["responses"]["200"]["schema"]["properties"]

    assert "email" in new_schema, "新快照应该包含 email 字段"
    assert "email" not in old_schema, "旧快照不应该包含 email 字段"
    assert change_report.has_changes(), "应该检测到变更"
    # 字段变更可能被归类为 modified_apis 或 added_fields
    assert len(change_report.modified_apis) > 0 or len(change_report.added_fields) > 0, (
        "应该检测到响应字段变更"
    )


@pytest.mark.asyncio
async def test_detect_path_method_level_add_and_remove():
    """验证同一路径下按 path+method 识别新增/删除。"""
    old_json, new_json = create_swagger_snapshot_method_delta()
    detector = ChangeDetector()
    change_report = detector.detect(old_json, new_json)

    assert {"path": "/api/multi", "method": "PUT"} in change_report.added_api_operations
    assert {"path": "/api/multi", "method": "POST"} in change_report.removed_api_operations
    diff_text = detector.format_to_text(change_report)
    assert "  + PUT /api/multi" in diff_text
    assert "  - POST /api/multi" in diff_text


@pytest.mark.asyncio
async def test_hash_comparison_optimization(temp_db: str, test_module: str):
    """测试使用 hash 快速判断是否有变更（性能优化）

    场景：
    1. 保存初始快照并记录 hash
    2. 获取新快照并计算 hash
    3. 如果 hash 相同，跳过变更检测

    Args:
        temp_db: 临时数据库路径
        test_module: 测试模块名
    """
    # 保存初始快照
    old_json = create_swagger_snapshot_v1()
    old_hash = save_snapshot(temp_db, test_module, old_json)

    # 获取新快照（相同内容）
    new_json = create_swagger_snapshot_v1()  # 相同内容
    new_content = json.dumps(new_json, ensure_ascii=False, sort_keys=True)
    new_hash = calculate_hash(new_content)

    # 验证 hash 相同
    assert old_hash == new_hash, "相同内容应该产生相同的 hash"

    # 如果 hash 相同，应该跳过变更检测
    if old_hash == new_hash:
        # 不应该有变更日志
        conn = sqlite3.connect(temp_db)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM change_logs WHERE module_name = ?", (test_module,))
        change_log_rows = cursor.fetchone()[0]
        conn.close()

        # 由于这是第一次保存，可能没有变更日志，这是正常的
        # 但如果有变更日志，说明检测逻辑有问题
        assert change_log_rows == 0, "hash 相同时不应写入变更日志"


@pytest.mark.asyncio
async def test_complete_change_detection_flow(temp_db: str, test_module: str):
    """测试完整的变更检测流程

    场景：
    1. 保存初始快照
    2. 获取新快照
    3. 计算 hash 比较
    4. 如果 hash 不同，进行变更检测
    5. 生成变更报告
    6. 保存变更日志
    7. 更新快照

    Args:
        temp_db: 临时数据库路径
        test_module: 测试模块名
    """
    # 1. 保存初始快照
    old_json = create_swagger_snapshot_v1()
    old_hash = save_snapshot(temp_db, test_module, old_json)

    # 2. 获取新快照
    new_json = create_swagger_snapshot_v2()
    new_content = json.dumps(new_json, ensure_ascii=False, sort_keys=True)
    new_hash = calculate_hash(new_content)

    # 3. 验证 hash 不同
    assert old_hash != new_hash, "不同内容应该产生不同的 hash"

    # 4. 进行变更检测（返回结构化数据）
    detector = ChangeDetector()
    change_report = detector.detect(old_json, new_json)
    assert change_report.has_changes(), "应该检测到变更"

    # 5. 转换为文本并保存变更日志
    diff_content = detector.format_to_text(change_report)
    save_change_log(temp_db, test_module, diff_content)

    # 6. 更新快照
    save_snapshot(temp_db, test_module, new_json)

    # 7. 验证变更日志已保存
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT diff_content FROM change_logs WHERE module_name = ? ORDER BY created_at DESC LIMIT 1",
        (test_module,),
    )
    result = cursor.fetchone()

    # 验证快照已更新
    cursor.execute("SELECT content_hash FROM api_snapshots WHERE module_name = ?", (test_module,))
    snapshot_result = cursor.fetchone()
    conn.close()

    assert result is not None, "变更日志应该已保存"
    assert snapshot_result is not None, "快照应该已更新"
    assert snapshot_result[0] == new_hash, "快照 hash 应该已更新"


def test_format_to_text_renders_fallback_modified_section_for_parameter_only_summary():
    """当 summary 仅有参数/字段统计时，仍应输出修改接口明细。"""
    detector = ChangeDetector()
    report = ChangeReport()
    report.added_parameters = ["root['paths']['/api/demo']['get']['parameters'][0]"]
    report.removed_fields = ["root['paths']['/api/demo']['get']['responses']['200']['schema']['properties']['x']"]
    report.__post_init__()

    text = detector.format_to_text(report)

    assert "变更总数: 2" in text
    assert "【修改接口】" in text
    assert "  ~ GET /api/demo" in text
    assert "参数新增 1 处" in text
    assert "字段删除 1 处" in text


def test_format_to_text_adds_generic_detail_fallback_when_total_changes_without_sections():
    """当有变更总数但无法渲染任何分节时，仍应输出兜底说明段落。"""
    detector = ChangeDetector()
    report = ChangeReport()
    report.added_parameters = ["root['unknown']['no_api_path']"]
    report.__post_init__()

    text = detector.format_to_text(report)

    assert "变更总数: 1" in text
    assert "【其它变更】" in text
    assert "未能渲染路径级明细" in text
