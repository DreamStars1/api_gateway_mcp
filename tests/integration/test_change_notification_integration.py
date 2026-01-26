"""变更检测与通知服务集成测试

测试完整的接口变动提醒流程，验证能够：
1. 检测 API 变更
2. 保存变更日志
3. 查找订阅者
4. 发送通知（邮件和飞书）
5. 处理多个模块的变更
"""
import json
import hashlib
import sqlite3
import tempfile
import os
from typing import Dict, Any, List, Optional
import pytest
import respx
from httpx import Response
from unittest.mock import Mock, patch

# 导入变更检测工具
from tests.integration.change_detection_utils import (
    detect_changes,
    format_change_report_to_text,
    format_change_report_for_email,
    format_change_report_for_feishu
)


def calculate_hash(content: str) -> str:
    """计算内容的 MD5 哈希值"""
    return hashlib.md5(content.encode('utf-8')).hexdigest()


# detect_changes, format_change_report_for_email, format_change_report_for_feishu 
# 已从 change_detection_utils 导入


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
        CREATE TABLE IF NOT EXISTS module_subscribers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            module_name TEXT NOT NULL,
            subscriber_name TEXT NOT NULL,
            notification_type TEXT NOT NULL,
            notification_address TEXT NOT NULL,
            is_active BOOLEAN DEFAULT 1,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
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


def create_test_module(db_path: str, module_name: str) -> None:
    """创建测试模块"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO api_modules (name, is_active, manual_control) VALUES (?, ?, ?)",
        (module_name, 1, 1)
    )
    conn.commit()
    conn.close()


def save_snapshot(db_path: str, module_name: str, swagger_json: Dict[str, Any]) -> str:
    """保存 Swagger 快照到数据库"""
    content_json = json.dumps(swagger_json, ensure_ascii=False, sort_keys=True)
    content_hash = calculate_hash(content_json)
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR REPLACE INTO api_snapshots (module_name, content_json, content_hash)
        VALUES (?, ?, ?)
    """, (module_name, content_json, content_hash))
    conn.commit()
    conn.close()
    
    return content_hash


def get_snapshot(db_path: str, module_name: str) -> Optional[Dict[str, Any]]:
    """从数据库获取 Swagger 快照"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT content_json FROM api_snapshots WHERE module_name = ?",
        (module_name,)
    )
    row = cursor.fetchone()
    conn.close()
    
    if row:
        return json.loads(row[0])
    return None


def save_change_log(db_path: str, module_name: str, diff_content: str) -> None:
    """保存变更日志到数据库"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO change_logs (module_name, diff_content) VALUES (?, ?)",
        (module_name, diff_content)
    )
    conn.commit()
    conn.close()


def get_subscribers(db_path: str, module_name: str) -> List[Dict[str, Any]]:
    """获取模块的活跃订阅者"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("""
        SELECT subscriber_name, notification_type, notification_address
        FROM module_subscribers
        WHERE module_name = ? AND is_active = 1
    """, (module_name,))
    rows = cursor.fetchall()
    conn.close()
    
    return [
        {
            "subscriber_name": row["subscriber_name"],
            "notification_type": row["notification_type"],
            "notification_address": row["notification_address"]
        }
        for row in rows
    ]


def create_subscriber(
    db_path: str,
    module_name: str,
    subscriber_name: str,
    notification_type: str,
    notification_address: str
) -> None:
    """创建订阅者"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO module_subscribers 
        (module_name, subscriber_name, notification_type, notification_address, is_active)
        VALUES (?, ?, ?, ?, ?)
    """, (module_name, subscriber_name, notification_type, notification_address, 1))
    conn.commit()
    conn.close()


@pytest.mark.asyncio
@patch('tests.integration.test_change_notification_integration.send_email')
@respx.mock
async def test_complete_change_detection_and_notification_flow(
    mock_send_email: Mock,
    temp_db: str
):
    """测试完整的变更检测和通知流程
    
    场景：
    1. 创建模块和订阅者
    2. 保存初始快照
    3. 检测到 API 变更
    4. 保存变更日志
    5. 查找订阅者
    6. 发送通知（邮件和飞书）
    7. 更新快照
    
    Args:
        mock_send_email: Mock 的邮件发送函数
        temp_db: 临时数据库路径
    """
    # 设置 mock
    mock_send_email.return_value = True
    
    module_name = "test-module"
    
    # 1. 创建模块
    create_test_module(temp_db, module_name)
    
    # 2. 创建订阅者
    create_subscriber(temp_db, module_name, "张三", "email", "zhangsan@example.com")
    create_subscriber(temp_db, module_name, "李四", "feishu", "https://open.feishu.cn/open-apis/bot/v2/hook/xxx")
    
    # 3. 保存初始快照
    old_json = {
        "swagger": "2.0",
        "info": {"version": "1.0.0", "title": "Test API"},
        "paths": {
            "/api/user": {
                "get": {
                    "summary": "获取用户信息",
                    "parameters": [{"name": "id", "in": "query", "type": "integer"}],
                    "responses": {"200": {"description": "成功"}}
                }
            }
        }
    }
    old_hash = save_snapshot(temp_db, module_name, old_json)
    
    # 4. 创建新快照（有变更）
    new_json = {
        "swagger": "2.0",
        "info": {"version": "1.1.0", "title": "Test API"},
        "paths": {
            "/api/user": {
                "get": {
                    "summary": "获取用户信息",
                    "parameters": [
                        {"name": "id", "in": "query", "type": "integer"},
                        {"name": "email", "in": "query", "type": "string"}  # 新增参数
                    ],
                    "responses": {"200": {"description": "成功"}}
                }
            },
            "/api/product": {  # 新增接口
                "get": {
                    "summary": "获取产品信息",
                    "parameters": [{"name": "id", "in": "query", "type": "integer"}],
                    "responses": {"200": {"description": "成功"}}
                }
            }
        }
    }
    new_content = json.dumps(new_json, ensure_ascii=False, sort_keys=True)
    new_hash = calculate_hash(new_content)
    
    # 5. 验证 hash 不同
    assert old_hash != new_hash, "不同内容应该产生不同的 hash"
    
    # 6. 检测变更（返回结构化数据）
    old_snapshot = get_snapshot(temp_db, module_name)
    assert old_snapshot is not None, "应该能获取到旧快照"
    
    change_report = detect_changes(old_snapshot, new_json)
    assert change_report.has_changes(), "应该检测到变更"
    
    # 7. 转换为文本并保存变更日志
    diff_content = format_change_report_to_text(change_report)
    save_change_log(temp_db, module_name, diff_content)
    
    # 8. 查找订阅者
    subscribers = get_subscribers(temp_db, module_name)
    assert len(subscribers) == 2, "应该有 2 个订阅者"
    
    # 9. 发送通知
    email_sent = 0
    feishu_sent = 0
    
    for subscriber in subscribers:
        if subscriber["notification_type"] == "email":
            email_content = format_change_report_for_email(change_report, module_name)
            # 在实际实现中，这里应该调用真实的邮件发送函数
            # 在测试中，我们使用 mock
            result = send_email(
                subscriber["notification_address"],
                email_content["subject"],
                email_content["body"]
            )
            if result:
                email_sent += 1
        
        elif subscriber["notification_type"] == "feishu":
            feishu_content = format_change_report_for_feishu(change_report, module_name)
            webhook_url = subscriber["notification_address"]
            
            # Mock HTTP 请求
            respx.post(webhook_url).mock(
                return_value=Response(
                    200,
                    json={"code": 0, "msg": "success"}
                )
            )
            
            # 在实际实现中，这里应该使用 httpx 发送 HTTP POST 请求
            import httpx
            async with httpx.AsyncClient() as client:
                try:
                    response = await client.post(webhook_url, json=feishu_content)
                    if response.status_code == 200:
                        feishu_sent += 1
                except (httpx.HTTPError, httpx.RequestError):
                    # 如果请求失败，跳过
                    pass
    
    # 10. 验证通知已发送
    assert email_sent > 0, "应该发送邮件通知"
    assert feishu_sent > 0, "应该发送飞书通知"
    
    # 11. 更新快照
    save_snapshot(temp_db, module_name, new_json)
    
    # 12. 验证快照已更新
    updated_snapshot = get_snapshot(temp_db, module_name)
    assert updated_snapshot is not None, "应该能获取到新快照"
    assert "/api/product" in updated_snapshot["paths"], "新快照应该包含新接口"
    
    # 13. 验证变更日志已保存
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT COUNT(*) FROM change_logs WHERE module_name = ?",
        (module_name,)
    )
    log_count = cursor.fetchone()[0]
    conn.close()
    
    assert log_count > 0, "应该保存了变更日志"


@pytest.mark.asyncio
async def test_multiple_modules_change_notification(temp_db: str):
    """测试多个模块同时发生变更时的通知流程
    
    场景：
    1. 创建多个模块
    2. 同一人订阅多个模块
    3. 多个模块都发生变更
    4. 验证该订阅者收到多个通知
    
    Args:
        temp_db: 临时数据库路径
    """
    modules = ["module1", "module2", "module3"]
    subscriber_name = "张三"
    subscriber_email = "zhangsan@example.com"
    
    # 1. 创建多个模块
    for module_name in modules:
        create_test_module(temp_db, module_name)
        create_subscriber(temp_db, module_name, subscriber_name, "email", subscriber_email)
        
        # 保存初始快照
        old_json = {
            "swagger": "2.0",
            "info": {"version": "1.0.0"},
            "paths": {f"/api/{module_name}/info": {"get": {"summary": "获取信息"}}}
        }
        save_snapshot(temp_db, module_name, old_json)
    
    # 2. 模拟多个模块都发生变更
    notifications = []
    
    for module_name in modules:
        # 获取旧快照
        old_snapshot = get_snapshot(temp_db, module_name)
        
        # 创建新快照（有变更）
        new_json = {
            "swagger": "2.0",
            "info": {"version": "1.1.0"},
            "paths": {
                f"/api/{module_name}/info": {"get": {"summary": "获取信息"}},
                f"/api/{module_name}/new": {"post": {"summary": "新增接口"}}  # 新增接口
            }
        }
        
        # 检测变更（返回结构化数据）
        change_report = detect_changes(old_snapshot, new_json)
        
        # 转换为文本并保存变更日志
        diff_content = format_change_report_to_text(change_report)
        save_change_log(temp_db, module_name, diff_content)
        
        # 获取订阅者
        subscribers = get_subscribers(temp_db, module_name)
        
        # 准备通知
        for subscriber in subscribers:
            if subscriber["notification_type"] == "email":
                email_content = format_change_report_for_email(change_report, module_name)
                notifications.append({
                    "module": module_name,
                    "subscriber": subscriber["subscriber_name"],
                    "address": subscriber["notification_address"],
                    "content": email_content
                })
        
        # 更新快照
        save_snapshot(temp_db, module_name, new_json)
    
    # 3. 验证通知
    assert len(notifications) == 3, "应该为 3 个模块准备通知"
    assert all(n["subscriber"] == subscriber_name for n in notifications), "所有通知都应该发送给同一人"
    assert all(n["address"] == subscriber_email for n in notifications), "所有通知都应该发送到同一邮箱"
    
    # 验证每个模块都有变更日志
    for module_name in modules:
        conn = sqlite3.connect(temp_db)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM change_logs WHERE module_name = ?",
            (module_name,)
        )
        log_count = cursor.fetchone()[0]
        conn.close()
        
        assert log_count > 0, f"模块 {module_name} 应该保存了变更日志"


def send_email(to: str, subject: str, body: str = "") -> bool:
    """发送邮件通知（模拟实现）"""
    print(f"[模拟邮件] 发送到: {to}")
    print(f"[模拟邮件] 主题: {subject}")
    return True
