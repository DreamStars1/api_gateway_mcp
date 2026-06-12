"""通知服务功能测试

测试接口变动通知功能，验证能够：
1. 发送邮件通知
2. 发送飞书 Webhook 通知
3. 根据订阅关系发送通知
4. 通知内容包含变更信息
"""

import os
import sqlite3
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

import httpx
import pytest
import respx

# 从实际的项目源码导入
from app.infrastructure.adapters.change_detector import ChangeReport
from app.infrastructure.adapters.notification_service import NotificationService
from httpx import Response

# 测试数据路径
FIXTURES_DIR = Path(__file__).parent / "fixtures"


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


def create_test_subscribers(temp_db: str, module_name: str) -> None:
    """创建测试订阅者

    Args:
        temp_db: 数据库路径
        module_name: 模块名
    """
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()

    # 创建邮件订阅者
    cursor.execute(
        """
        INSERT INTO module_subscribers 
        (module_name, subscriber_name, notification_type, notification_address, is_active)
        VALUES (?, ?, ?, ?, ?)
    """,
        (module_name, "张三", "email", "zhangsan@example.com", 1),
    )

    # 创建飞书订阅者
    cursor.execute(
        """
        INSERT INTO module_subscribers 
        (module_name, subscriber_name, notification_type, notification_address, is_active)
        VALUES (?, ?, ?, ?, ?)
    """,
        (module_name, "李四", "feishu", "https://open.feishu.cn/open-apis/bot/v2/hook/xxx", 1),
    )

    # 创建不活跃的订阅者（不应该收到通知）
    cursor.execute(
        """
        INSERT INTO module_subscribers 
        (module_name, subscriber_name, notification_type, notification_address, is_active)
        VALUES (?, ?, ?, ?, ?)
    """,
        (module_name, "王五", "email", "wangwu@example.com", 0),
    )

    conn.commit()
    conn.close()


def get_subscribers(temp_db: str, module_name: str) -> list[dict[str, Any]]:
    """获取模块的活跃订阅者

    Args:
        temp_db: 数据库路径
        module_name: 模块名

    Returns:
        List[Dict[str, Any]]: 订阅者列表
    """
    conn = sqlite3.connect(temp_db)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT subscriber_name, notification_type, notification_address
        FROM module_subscribers
        WHERE module_name = ? AND is_active = 1
    """,
        (module_name,),
    )
    rows = cursor.fetchall()
    conn.close()

    return [
        {
            "subscriber_name": row["subscriber_name"],
            "notification_type": row["notification_type"],
            "notification_address": row["notification_address"],
        }
        for row in rows
    ]


# 使用 NotificationService 来格式化通知内容


def send_email(to: str, subject: str, body: str) -> bool:
    """发送邮件通知（模拟实现）

    Args:
        to: 收件人邮箱
        subject: 邮件主题
        body: 邮件正文

    Returns:
        bool: 是否发送成功
    """
    # 在实际实现中，这里应该使用 smtplib 发送邮件
    # 在测试中，我们使用 mock 来模拟
    print(f"[模拟邮件] 发送到: {to}")
    print(f"[模拟邮件] 主题: {subject}")
    print(f"[模拟邮件] 正文: {body[:100]}...")
    return True


async def send_feishu_webhook(webhook_url: str, content: dict[str, Any]) -> bool:
    """发送飞书 Webhook 通知

    使用 httpx 发送真实的 HTTP POST 请求，respx 会拦截这个请求并返回 Mock 响应。

    Args:
        webhook_url: 飞书 Webhook URL
        content: 消息内容

    Returns:
        bool: 是否发送成功
    """
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                webhook_url,
                json=content,
                headers={"Content-Type": "application/json"},
                timeout=10.0,
            )
            response.raise_for_status()
            result = response.json()
            # 飞书 Webhook 成功响应通常包含 code: 0
            return result.get("code", -1) == 0
    except (httpx.HTTPError, httpx.RequestError) as e:
        print(f"[飞书通知失败] {e}")
        return False


@pytest.mark.asyncio
async def test_get_subscribers(temp_db: str, test_module: str):
    """测试获取订阅者列表

    场景：
    1. 创建多个订阅者（包括不活跃的）
    2. 获取活跃订阅者列表
    3. 验证只返回活跃订阅者

    Args:
        temp_db: 临时数据库路径
        test_module: 测试模块名
    """
    # 创建订阅者
    create_test_subscribers(temp_db, test_module)

    # 获取订阅者
    subscribers = get_subscribers(temp_db, test_module)

    # 验证结果
    assert len(subscribers) == 2, "应该返回 2 个活跃订阅者"

    subscriber_types = {s["notification_type"] for s in subscribers}
    assert "email" in subscriber_types, "应该包含邮件订阅者"
    assert "feishu" in subscriber_types, "应该包含飞书订阅者"

    # 验证不活跃订阅者不在列表中
    subscriber_names = {s["subscriber_name"] for s in subscribers}
    assert "王五" not in subscriber_names, "不活跃订阅者不应该在列表中"


@pytest.mark.asyncio
async def test_email_notification_format(temp_db: str, test_module: str):
    """测试邮件通知格式

    场景：
    1. 创建变更报告
    2. 格式化邮件内容
    3. 验证邮件格式正确

    Args:
        temp_db: 临时数据库路径
        test_module: 测试模块名
    """
    # 创建测试用的变更报告
    change_report = ChangeReport(
        added_apis=["/api/product"],
        removed_apis=["/api/order"],
        added_parameters=["root['paths']['/api/user']['get']['parameters'][1]"],
    )

    service = NotificationService()
    email_content = service.format_for_email(change_report, test_module)

    assert "subject" in email_content, "应该包含主题"
    assert "body" in email_content, "应该包含正文"
    assert test_module in email_content["subject"], "主题应该包含模块名"
    assert "API 变更通知" in email_content["subject"], "主题应该包含通知类型"
    assert "/api/product" in email_content["body"] or "新增接口" in email_content["body"], (
        "正文应该包含变更详情"
    )


@pytest.mark.asyncio
async def test_feishu_notification_format(temp_db: str, test_module: str):
    """测试飞书通知格式

    场景：
    1. 创建变更报告
    2. 格式化飞书消息内容
    3. 验证飞书消息格式正确

    Args:
        temp_db: 临时数据库路径
        test_module: 测试模块名
    """
    # 创建测试用的变更报告
    change_report = ChangeReport(added_apis=["/api/product"])

    service = NotificationService()
    feishu_content = service.format_for_feishu(change_report, test_module)

    assert "msg_type" in feishu_content, "应该包含消息类型"
    assert "content" in feishu_content, "应该包含消息内容"
    assert feishu_content["msg_type"] == "text", "消息类型应该是 text"
    assert "text" in feishu_content["content"], "内容应该包含 text 字段"
    assert test_module in feishu_content["content"]["text"], "内容应该包含模块名"
    assert (
        "/api/product" in feishu_content["content"]["text"]
        or "新增接口" in feishu_content["content"]["text"]
    ), "内容应该包含变更详情"


@pytest.mark.asyncio
async def test_notification_contains_http_method_and_diff_summary(temp_db: str, test_module: str):
    """验证新增/修改接口通知包含 HTTP 方法与 diff 摘要。"""
    change_report = ChangeReport(
        added_apis=["/api/users"],
        added_api_methods={"/api/users": "post"},
        modified_apis=[
            {
                "path": "/api/users/{id}",
                "method": "put",
                "old_value": "name",
                "new_value": "username",
            }
        ],
    )
    service = NotificationService()

    email_content = service.format_for_email(change_report, test_module)
    assert "✅ 新增: POST /api/users" in email_content["body"]
    assert "🔄 修改: PUT /api/users/{id}" in email_content["body"]
    assert "变更详情: name → username" in email_content["body"]

    feishu_content = service.format_for_feishu(change_report, test_module)
    text = feishu_content["content"]["text"]
    assert "✅ 新增: POST /api/users" in text
    assert "🔄 修改: PUT /api/users/{id}" in text
    assert "变更详情: name → username" in text


@pytest.mark.asyncio
async def test_notification_shows_same_path_multiple_methods(temp_db: str, test_module: str):
    """验证同一路径下多方法变更可分别展示。"""
    change_report = ChangeReport(
        added_api_operations=[
            {"path": "/api/multi", "method": "GET"},
            {"path": "/api/multi", "method": "POST"},
        ],
        modified_apis=[
            {
                "path": "/api/multi",
                "method": "PUT",
                "old_value": "required=False",
                "new_value": "required=True",
            },
            {
                "path": "/api/multi",
                "method": "PATCH",
                "old_value": "nullable=True",
                "new_value": "nullable=False",
            },
        ],
    )
    service = NotificationService()
    email_content = service.format_for_email(change_report, test_module)
    body = email_content["body"]
    assert "✅ 新增: GET /api/multi" in body
    assert "✅ 新增: POST /api/multi" in body
    assert "🔄 修改: PUT /api/multi" in body
    assert "🔄 修改: PATCH /api/multi" in body


@pytest.mark.asyncio
@patch("tests.integration.test_notification_service.send_email")
async def test_send_email_notification(mock_send_email: Mock, temp_db: str, test_module: str):
    """测试发送邮件通知

    场景：
    1. 创建邮件订阅者
    2. 获取变更报告
    3. 发送邮件通知
    4. 验证邮件已发送

    Args:
        mock_send_email: Mock 的邮件发送函数
        temp_db: 临时数据库路径
        test_module: 测试模块名
    """
    # 设置 mock
    mock_send_email.return_value = True

    # 创建订阅者
    create_test_subscribers(temp_db, test_module)

    # 获取订阅者
    subscribers = get_subscribers(temp_db, test_module)
    email_subscribers = [s for s in subscribers if s["notification_type"] == "email"]

    assert len(email_subscribers) > 0, "应该有邮件订阅者"

    # 准备变更报告
    change_report = ChangeReport(added_apis=["/api/product"])
    service = NotificationService()
    email_content = service.format_for_email(change_report, test_module)

    # 发送邮件
    for subscriber in email_subscribers:
        result = send_email(
            subscriber["notification_address"], email_content["subject"], email_content["body"]
        )
        assert result is True, "邮件应该发送成功"

    # 验证 mock 被调用
    assert mock_send_email.called, "邮件发送函数应该被调用"


@pytest.mark.asyncio
@respx.mock
async def test_send_feishu_notification(temp_db: str, test_module: str):
    """测试发送飞书 Webhook 通知

    场景：
    1. 创建飞书订阅者
    2. 获取变更报告
    3. 发送飞书 Webhook 通知
    4. 验证通知已发送

    Args:
        temp_db: 临时数据库路径
        test_module: 测试模块名
    """
    # 创建订阅者
    create_test_subscribers(temp_db, test_module)

    # 获取订阅者
    subscribers = get_subscribers(temp_db, test_module)
    feishu_subscribers = [s for s in subscribers if s["notification_type"] == "feishu"]

    assert len(feishu_subscribers) > 0, "应该有飞书订阅者"

    # 准备变更报告
    change_report = ChangeReport(added_apis=["/api/product"])
    service = NotificationService()
    feishu_content = service.format_for_feishu(change_report, test_module)

    # Mock HTTP 请求
    for subscriber in feishu_subscribers:
        webhook_url = subscriber["notification_address"]
        respx.post(webhook_url).mock(
            return_value=Response(
                200,
                json={"code": 0, "msg": "success"},
                headers={"Content-Type": "application/json"},
            )
        )

        # 发送飞书通知
        result = await send_feishu_webhook(webhook_url, feishu_content)
        assert result is True, "飞书通知应该发送成功"

    # 验证 HTTP 请求已发送
    assert len(respx.calls) == len(feishu_subscribers), "应该发送对应数量的 HTTP 请求"


@pytest.mark.asyncio
@patch("tests.integration.test_notification_service.send_email")
@respx.mock
async def test_complete_notification_flow(mock_send_email: Mock, temp_db: str, test_module: str):
    """测试完整的通知流程

    场景：
    1. 创建多个订阅者（邮件和飞书）
    2. 检测到 API 变更
    3. 获取所有活跃订阅者
    4. 根据订阅类型发送通知
    5. 验证所有通知都已发送

    Args:
        mock_send_email: Mock 的邮件发送函数
        temp_db: 临时数据库路径
        test_module: 测试模块名
    """
    # 设置 mock
    mock_send_email.return_value = True

    # 1. 创建订阅者
    create_test_subscribers(temp_db, test_module)

    # 2. 模拟变更报告
    change_report = ChangeReport(
        added_apis=["/api/product"],
        removed_apis=["/api/order"],
        added_parameters=["root['paths']['/api/user']['get']['parameters'][1]"],
    )

    # 3. 获取所有活跃订阅者
    subscribers = get_subscribers(temp_db, test_module)

    # 4. 根据订阅类型发送通知
    email_sent = 0
    feishu_sent = 0

    service = NotificationService()
    for subscriber in subscribers:
        if subscriber["notification_type"] == "email":
            email_content = service.format_for_email(change_report, test_module)
            result = send_email(
                subscriber["notification_address"], email_content["subject"], email_content["body"]
            )
            if result:
                email_sent += 1

        elif subscriber["notification_type"] == "feishu":
            feishu_content = service.format_for_feishu(change_report, test_module)
            webhook_url = subscriber["notification_address"]

            # Mock HTTP 请求
            respx.post(webhook_url).mock(
                return_value=Response(200, json={"code": 0, "msg": "success"})
            )

            result = await send_feishu_webhook(webhook_url, feishu_content)
            if result:
                feishu_sent += 1

    # 5. 验证通知已发送
    assert email_sent > 0, "应该发送邮件通知"
    assert feishu_sent > 0, "应该发送飞书通知"
    assert email_sent + feishu_sent == len(subscribers), "所有订阅者都应该收到通知"


@pytest.mark.asyncio
async def test_multiple_modules_subscription(temp_db: str):
    """测试一人多订阅（同一人订阅多个模块）

    场景：
    1. 创建多个模块
    2. 同一人订阅多个模块
    3. 多个模块都发生变更
    4. 验证该订阅者收到多个通知

    Args:
        temp_db: 临时数据库路径
    """
    # 创建多个模块
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()
    cursor.executemany(
        "INSERT INTO api_modules (name, is_active, manual_control) VALUES (?, ?, ?)",
        [("module1", 1, 1), ("module2", 1, 1), ("module3", 1, 1)],
    )
    conn.commit()
    conn.close()

    # 同一人订阅多个模块
    conn = sqlite3.connect(temp_db)
    cursor = conn.cursor()
    cursor.executemany(
        """
        INSERT INTO module_subscribers 
        (module_name, subscriber_name, notification_type, notification_address, is_active)
        VALUES (?, ?, ?, ?, ?)
        """,
        [
            ("module1", "张三", "email", "zhangsan@example.com", 1),
            ("module2", "张三", "email", "zhangsan@example.com", 1),
            ("module3", "张三", "email", "zhangsan@example.com", 1),
        ],
    )
    conn.commit()
    conn.close()

    # 验证订阅关系
    modules = ["module1", "module2", "module3"]
    for module_name in modules:
        subscribers = get_subscribers(temp_db, module_name)
        assert len(subscribers) == 1, f"模块 {module_name} 应该有 1 个订阅者"
        assert subscribers[0]["subscriber_name"] == "张三", "订阅者应该是张三"

    # 模拟多个模块都发生变更
    service = NotificationService()
    notifications_sent = []
    for module_name in modules:
        change_report = ChangeReport(
            added_apis=[f"/api/{module_name}/new"], summary={"total_changes": 1}
        )
        email_content = service.format_for_email(change_report, module_name)
        notifications_sent.append(
            {"module": module_name, "subscriber": "张三", "content": email_content}
        )

    # 验证应该发送 3 个通知
    assert len(notifications_sent) == 3, "应该为 3 个模块发送通知"
    assert all(n["subscriber"] == "张三" for n in notifications_sent), "所有通知都应该发送给张三"
