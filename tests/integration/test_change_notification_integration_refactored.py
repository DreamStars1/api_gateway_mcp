"""变更检测与通知服务集成测试（重构版）

测试完整的接口变动提醒流程，验证 MonitorService 能够：
1. 检测 API 变更
2. 保存变更日志
3. 查找订阅者
4. 发送通知（邮件和飞书）
5. 处理多个模块的变更

注意：这个测试文件测试的是实际的服务层代码，而不是测试文件中的"影子代码"。
"""
import json
import sqlite3
import tempfile
import os
from typing import Dict, Any
import pytest
import respx
from httpx import Response
from unittest.mock import Mock, patch, AsyncMock

# 从实际的项目源码导入
from app.infrastructure.adapters.database_repo import DatabaseRepository
from app.infrastructure.adapters.change_detector import ChangeDetector, ChangeReport
from app.infrastructure.adapters.notification_service import NotificationService
from app.application.services.monitor_service import MonitorService


@pytest.fixture
def temp_db():
    """临时 SQLite 数据库 fixture"""
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    
    # 使用 DatabaseRepository 初始化数据库结构
    db_repo = DatabaseRepository(db_path=db_path)
    
    yield db_path
    
    # 清理
    if os.path.exists(db_path):
        os.remove(db_path)


@pytest.fixture
def db_repo(temp_db: str) -> DatabaseRepository:
    """数据库仓库 fixture"""
    return DatabaseRepository(db_path=temp_db)


@pytest.fixture
def notification_service() -> NotificationService:
    """通知服务 fixture（使用 mock 配置）"""
    return NotificationService(
        smtp_host="localhost",
        smtp_port=587,
        smtp_user="test",
        smtp_password="test",
        smtp_from="test@example.com"
    )


@pytest.fixture
def monitor_service(
    temp_db: str,
    db_repo: DatabaseRepository,
    notification_service: NotificationService
) -> MonitorService:
    """监控服务 fixture"""
    return MonitorService(
        base_url="http://localhost:8080",
        db_repo=db_repo,
        notification_service=notification_service
    )


def create_test_module(db_repo: DatabaseRepository, module_name: str) -> None:
    """创建测试模块"""
    db_repo.insert_module(name=module_name, is_active=True, manual_control=True)


def create_test_subscriber(
    db_repo: DatabaseRepository,
    module_name: str,
    subscriber_name: str,
    notification_type: str,
    notification_address: str
) -> None:
    """创建测试订阅者"""
    conn = sqlite3.connect(db_repo.db_path)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO module_subscribers 
        (module_name, subscriber_name, notification_type, notification_address, is_active)
        VALUES (?, ?, ?, ?, ?)
    """, (module_name, subscriber_name, notification_type, notification_address, 1))
    conn.commit()
    conn.close()


@pytest.mark.asyncio
@patch.object(NotificationService, 'send_email', new_callable=AsyncMock)
@patch.object(NotificationService, 'send_feishu_webhook', new_callable=AsyncMock)
@respx.mock
async def test_monitor_service_detects_and_notifies_changes(
    mock_send_feishu: AsyncMock,
    mock_send_email: AsyncMock,
    monitor_service: MonitorService,
    db_repo: DatabaseRepository
):
    """测试 MonitorService 能够检测变更并发送通知
    
    场景：
    1. 创建模块和订阅者
    2. 保存初始快照
    3. 模拟后端返回新的 Swagger JSON
    4. 调用 MonitorService.check_module_changes
    5. 验证变更被检测到，通知被发送
    
    Args:
        mock_send_feishu: Mock 的飞书发送函数
        mock_send_email: Mock 的邮件发送函数
        monitor_service: 监控服务实例
        db_repo: 数据库仓库实例
    """
    # 设置 mock
    mock_send_email.return_value = True
    mock_send_feishu.return_value = True
    
    module_name = "test-module"
    
    # 1. 创建模块
    create_test_module(db_repo, module_name)
    
    # 2. 创建订阅者
    create_test_subscriber(db_repo, module_name, "张三", "email", "zhangsan@example.com")
    create_test_subscriber(db_repo, module_name, "李四", "feishu", "https://open.feishu.cn/open-apis/bot/v2/hook/xxx")
    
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
    old_content = json.dumps(old_json, ensure_ascii=False, sort_keys=True)
    db_repo.save_snapshot(module_name, old_content, "old_hash")
    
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
    
    # 5. Mock MonitorService._fetch_swagger_json 返回新 JSON
    monitor_service._fetch_swagger_json = AsyncMock(return_value=new_json)
    
    # 6. 执行变更检测
    result = await monitor_service.check_module_changes(module_name)
    
    # 7. 验证变更被检测到
    assert result is True, "应该检测到变更"
    
    # 8. 验证变更日志已保存
    log_count = db_repo.get_change_logs_count(module_name)
    assert log_count > 0, "应该保存了变更日志"
    
    # 9. 验证通知被发送
    # 由于 notify_subscribers 内部调用 send_email 和 send_feishu_webhook，
    # 而这些方法被 mock 了，我们需要验证它们是否被调用
    # 注意：notify_subscribers 是异步的，但我们已经 await 了 check_module_changes，
    # 所以 notify_subscribers 应该已经完成
    
    # 验证邮件和飞书通知都被发送
    # 注意：由于 notify_subscribers 会遍历订阅者并调用相应的方法，
    # 所以 mock_send_email 和 mock_send_feishu 应该被调用
    assert mock_send_email.called, "应该发送邮件通知"
    assert mock_send_feishu.called, "应该发送飞书通知"
    
    # 10. 验证快照已更新
    updated_snapshot = db_repo.get_snapshot(module_name)
    assert updated_snapshot is not None, "快照应该已更新"
    assert "/api/product" in updated_snapshot["paths"], "新快照应该包含新接口"


@pytest.mark.asyncio
async def test_change_detector_detects_changes():
    """测试 ChangeDetector 能够正确检测变更"""
    detector = ChangeDetector()
    
    old_json = {
        "swagger": "2.0",
        "paths": {
            "/api/user": {"get": {"summary": "获取用户"}}
        }
    }
    
    new_json = {
        "swagger": "2.0",
        "paths": {
            "/api/user": {"get": {"summary": "获取用户"}},
            "/api/product": {"get": {"summary": "获取产品"}}  # 新增接口
        }
    }
    
    report = detector.detect(old_json, new_json)
    
    assert report.has_changes(), "应该检测到变更"
    assert len(report.added_apis) > 0, "应该检测到新增接口"


@pytest.mark.asyncio
async def test_notification_service_formats_content():
    """测试 NotificationService 能够正确格式化通知内容"""
    service = NotificationService()
    
    # 创建变更报告（会自动计算 summary）
    report = ChangeReport(
        added_apis=["/api/product"],
        removed_apis=["/api/order"]
    )
    # summary 会在 __post_init__ 中自动计算
    
    # 测试邮件格式化
    email_content = service.format_for_email(report, "test-module")
    assert "subject" in email_content
    assert "body" in email_content
    assert "test-module" in email_content["subject"]
    assert "2 处接口变动" in email_content["subject"]
    
    # 测试飞书格式化
    feishu_content = service.format_for_feishu(report, "test-module")
    assert "msg_type" in feishu_content
    assert "content" in feishu_content
    assert feishu_content["msg_type"] == "text"
    assert "test-module" in feishu_content["content"]["text"]
