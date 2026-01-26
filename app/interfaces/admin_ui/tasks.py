"""定时任务管理页面

提供定时任务的主动触发和测试功能。
"""
import asyncio
import streamlit as st
from typing import Dict, Any

from app.infrastructure.adapters.database_repo import DatabaseRepository
from app.infrastructure.adapters.notification_service import NotificationService
from app.application.services.monitor_service import MonitorService
from app.infrastructure.config import settings


def get_database_path() -> str:
    """获取数据库路径"""
    db_path = settings.project_root / "data" / "api_gateway.db"
    return str(db_path)


def get_monitor_service() -> MonitorService:
    """获取监控服务实例"""
    db_path = get_database_path()
    db_repo = DatabaseRepository(db_path=db_path)
    
    # 打印环境变量配置（用于调试）
    import os
    print(f"[配置检查] 环境变量检查:")
    print(f"  - 系统环境变量 SMTP_HOST: {os.environ.get('SMTP_HOST', '(未设置)')}")
    print(f"  - 系统环境变量 SMTP_USER: {os.environ.get('SMTP_USER', '(未设置)')}")
    print(f"  - 系统环境变量 SMTP_PASSWORD: {'已设置' if os.environ.get('SMTP_PASSWORD') else '(未设置)'}")
    print(f"  - 系统环境变量 SMTP_FROM: {os.environ.get('SMTP_FROM', '(未设置)')}")
    print(f"[配置检查] Settings 对象读取的 SMTP 配置:")
    print(f"  - SMTP_HOST: {settings.smtp_host}")
    print(f"  - SMTP_PORT: {settings.smtp_port}")
    print(f"  - SMTP_USER: {settings.smtp_user if settings.smtp_user else '(未配置)'}")
    print(f"  - SMTP_PASSWORD: {'已配置' if settings.smtp_password else '(未配置)'}")
    print(f"  - SMTP_FROM: {settings.smtp_from if settings.smtp_from else '(未配置)'}")
    
    # 初始化通知服务（从配置读取）
    notification_service = NotificationService(
        smtp_host=settings.smtp_host,
        smtp_port=settings.smtp_port,
        smtp_user=settings.smtp_user,
        smtp_password=settings.smtp_password,
        smtp_from=settings.smtp_from
    )
    
    # 获取 Swagger 基础 URL
    base_url = settings.get_swagger_base_url()
    
    return MonitorService(
        base_url=base_url,
        db_repo=db_repo,
        notification_service=notification_service
    )


async def run_service_discovery_async(auto_detect_changes: bool = False) -> Dict[str, Any]:
    """异步执行服务发现
    
    Args:
        auto_detect_changes: 是否在服务发现后自动执行变更检测，默认 False
    """
    try:
        monitor_service = get_monitor_service()
        result = await monitor_service.run_service_discovery(auto_detect_changes=auto_detect_changes)
        
        message = "✅ 服务发现完成"
        if auto_detect_changes and "change_detection" in result:
            cd_data = result["change_detection"]
            message += f"，检查了 {cd_data.get('checked_modules', 0)} 个模块，发现 {cd_data.get('changed_modules', 0)} 个变更"
        
        return {
            "success": True,
            "message": message,
            "data": result
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"❌ 服务发现失败: {str(e)}"
        }


async def run_change_detection_async() -> Dict[str, Any]:
    """异步执行变更检测"""
    try:
        monitor_service = get_monitor_service()
        result = await monitor_service.run_change_detection()
        return {
            "success": True,
            "message": f"✅ 变更检测完成: 检查了 {result['checked_modules']} 个模块，发现 {result['changed_modules']} 个变更",
            "data": result
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"❌ 变更检测失败: {str(e)}"
        }


async def run_full_check_async() -> Dict[str, Any]:
    """异步执行完整检查（服务发现 + 变更检测）"""
    try:
        monitor_service = get_monitor_service()
        result = await monitor_service.run_full_check()
        return {
            "success": True,
            "message": "✅ 完整检查完成",
            "data": result
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"❌ 完整检查失败: {str(e)}"
        }


async def test_single_module_async(module_name: str) -> Dict[str, Any]:
    """测试单个模块的变更检测"""
    try:
        monitor_service = get_monitor_service()
        has_changes = await monitor_service.check_module_changes(module_name)
        return {
            "success": True,
            "message": f"✅ 模块 {module_name} 检查完成",
            "has_changes": has_changes
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"❌ 模块 {module_name} 检查失败: {str(e)}"
        }


async def send_change_log_notification_async(
    module_name: str,
    diff_content: str,
    created_at: str
) -> Dict[str, Any]:
    """手动发送变更日志通知给订阅者
    
    Args:
        module_name: 模块名
        diff_content: 变更日志内容（文本格式）
        created_at: 变更时间
        
    Returns:
        Dict[str, Any]: 发送结果
    """
    try:
        monitor_service = get_monitor_service()
        db_repo = DatabaseRepository(db_path=get_database_path())
        
        # 获取订阅者
        subscribers = db_repo.get_subscribers(module_name)
        
        if not subscribers:
            return {
                "success": False,
                "message": f"模块 {module_name} 没有活跃的订阅者"
            }
        
        # 构建通知内容
        notification_service = monitor_service.notification_service
        
        # 打印订阅者信息
        print(f"[手动通知] 模块: {module_name}")
        print(f"[手动通知] 订阅者数量: {len(subscribers)}")
        for idx, sub in enumerate(subscribers, 1):
            print(f"[手动通知] 订阅者 #{idx}: {sub.get('subscriber_name', 'unknown')} ({sub.get('notification_type', 'unknown')}) -> {sub.get('notification_address', 'unknown')}")
        
        # 打印通知服务配置
        print(f"[手动通知] 通知服务配置:")
        print(f"  - SMTP Host: {notification_service.smtp_host}")
        print(f"  - SMTP Port: {notification_service.smtp_port}")
        print(f"  - SMTP User: {notification_service.smtp_user if notification_service.smtp_user else '(未配置)'}")
        print(f"  - SMTP Password: {'已配置' if notification_service.smtp_password else '(未配置)'}")
        print(f"  - SMTP From: {notification_service.smtp_from if notification_service.smtp_from else '(未配置)'}")
        
        # 发送通知（使用文本内容）
        sent_count = 0
        failed_count = 0
        error_details = []
        
        # 添加发送间隔，避免频率限制（QQ 邮箱可能有发送频率限制）
        send_interval = 2.0  # 每个订阅者之间间隔 2 秒
        
        for idx, subscriber in enumerate(subscribers, 1):
            # 在发送多个订阅者时，添加间隔避免频率限制
            if idx > 1:
                print(f"[手动通知] 等待 {send_interval} 秒后发送下一个订阅者（避免频率限制）...")
                await asyncio.sleep(send_interval)
            try:
                notification_type = subscriber["notification_type"]
                notification_address = subscriber["notification_address"]
                subscriber_name = subscriber.get("subscriber_name", "unknown")
                
                print(f"[手动通知] 正在发送给 {subscriber_name} ({notification_type})...")
                
                if notification_type == "email":
                    # 邮件通知 - 使用摘要格式
                    # 从 diff_content 中解析变更的接口列表（只包含新增和修改的接口，去重）
                    changed_apis = []
                    added_apis = set()  # 用于去重
                    modified_apis = set()  # 用于去重
                    lines = diff_content.split('\n')
                    
                    # 统计信息
                    added_count = 0
                    modified_count = 0
                    
                    for line in lines:
                        line = line.strip()
                        if line.startswith('+ ') and ('/api/' in line or '/v' in line or line.startswith('+ /')):
                            # 新增接口
                            api_path = line.replace('+ ', '').split()[0] if ' ' in line else line.replace('+ ', '')
                            if api_path.startswith('/') and api_path not in added_apis:
                                added_apis.add(api_path)
                                changed_apis.append(f"  ✅ 新增: {api_path}")
                                added_count += 1
                        elif line.startswith('~ ') and ('/api/' in line or '/v' in line or line.startswith('~ /')):
                            # 修改接口（去重）
                            api_path = line.replace('~ ', '').split()[0] if ' ' in line else line.replace('~ ', '')
                            if api_path.startswith('/') and api_path not in modified_apis:
                                modified_apis.add(api_path)
                                changed_apis.append(f"  🔄 修改: {api_path}")
                                modified_count += 1
                        # 不再处理删除接口、参数变更、字段变更等详细信息
                    
                    api_list_text = "\n".join(changed_apis) if changed_apis else "  （无接口变更）"
                    # 只统计新增和修改的接口数量
                    total_changes = added_count + modified_count
                    if total_changes == 0:
                        # 如果统计为0，尝试从 diff_content 行数估算
                        total_changes = len([l for l in lines if l.strip() and not l.strip().startswith('===')])
                    
                    # 生成 Prompt
                    prompt_sections = []
                    
                    if added_apis:
                        prompt_sections.append("【新增接口 - 生成 API 和 JSDoc】")
                        prompt_sections.append("对于以下新增接口，请使用 MCP 工具查询接口详情，并生成对应的 API 函数和 JSDoc 注释：")
                        for api_path in sorted(added_apis):
                            prompt_sections.append(f"  - {api_path}")
                        prompt_sections.append("")
                        prompt_sections.append("操作步骤：")
                        prompt_sections.append("1. 使用 MCP 工具查询接口详情：")
                        prompt_sections.append(f"   - 先调用 mcp://gateway/docs/{module_name} 获取接口列表")
                        prompt_sections.append("   - 找到对应的接口，获取其 HTTP 方法（GET/POST/PUT/DELETE 等）")
                        prompt_sections.append(f"   - 调用 mcp://gateway/api/{module_name}/{{path}}/{{method}} 获取完整的接口定义")
                        prompt_sections.append("2. 根据接口定义生成：")
                        prompt_sections.append("   - TypeScript/JavaScript API 函数（包含请求参数类型、返回值类型）")
                        prompt_sections.append("   - 完整的 JSDoc 注释（包含 @param、@returns、@example 等）")
                        prompt_sections.append("   - 错误处理逻辑")
                        prompt_sections.append("")
                    
                    if modified_apis:
                        prompt_sections.append("【修改接口 - 更新对应逻辑】")
                        prompt_sections.append("对于以下修改接口，请使用 MCP 工具查询最新接口定义，并更新相关代码：")
                        for api_path in sorted(modified_apis):
                            prompt_sections.append(f"  - {api_path}")
                        prompt_sections.append("")
                        prompt_sections.append("操作步骤：")
                        prompt_sections.append("1. 使用 MCP 工具查询最新接口定义：")
                        prompt_sections.append(f"   - 调用 mcp://gateway/api/{module_name}/{{path}}/{{method}} 获取最新的接口定义")
                        prompt_sections.append("2. 对比旧代码和新定义，更新以下内容：")
                        prompt_sections.append("   - 更新请求参数类型和验证逻辑")
                        prompt_sections.append("   - 更新返回值类型和处理逻辑")
                        prompt_sections.append("   - 更新 JSDoc 注释")
                        prompt_sections.append("   - 检查并更新相关的业务逻辑代码")
                        prompt_sections.append("")
                    
                    prompt_text = "\n".join(prompt_sections) if prompt_sections else ""
                    
                    subject = f"【API 变更通知】模块 {module_name} 发生 {total_changes} 处接口变动"
                    body = f"""
您好，

检测到模块 {module_name} 的 API 接口发生变更。

📊 变更统计：
  - 新增接口: {added_count} 个
  - 修改接口: {modified_count} 个
  - 变更总数: {total_changes} 处

📋 变更的接口列表：
{api_list_text}

💡 使用 Cursor 自动修复：
  1. 在 Cursor 中打开相关代码文件
  2. 使用 MCP 工具获取变更详情：mcp://gateway/changes/{module_name}
  3. 根据变更信息自动修改代码

{prompt_text}

📝 查看完整变更详情：
  请访问管理界面查看完整的变更日志和详细信息。

此致
API Gateway MCP Server
                    """.strip()
                    
                    success = await notification_service.send_email(
                        to=notification_address,
                        subject=subject,
                        body=body
                    )
                    if success:
                        sent_count += 1
                        print(f"[手动通知] ✅ 邮件发送成功给 {subscriber_name}")
                    else:
                        failed_count += 1
                        error_msg = f"邮件发送失败（请查看上方日志了解详情）"
                        error_details.append(f"{subscriber_name} ({notification_type}): {error_msg}")
                        print(f"[手动通知] ❌ 邮件发送失败给 {subscriber_name}")
                        
                elif notification_type == "feishu":
                    # 飞书通知 - 使用与邮件通知相同的格式化逻辑
                    # 从 diff_content 中解析变更的接口列表（只包含新增和修改的接口，去重）
                    changed_apis = []
                    added_apis = set()  # 用于去重
                    modified_apis = set()  # 用于去重
                    lines = diff_content.split('\n')
                    
                    # 统计信息
                    added_count = 0
                    modified_count = 0
                    
                    for line in lines:
                        line = line.strip()
                        if line.startswith('+ ') and ('/api/' in line or '/v' in line or line.startswith('+ /')):
                            # 新增接口
                            api_path = line.replace('+ ', '').split()[0] if ' ' in line else line.replace('+ ', '')
                            if api_path.startswith('/') and api_path not in added_apis:
                                added_apis.add(api_path)
                                changed_apis.append(f"  ✅ 新增: {api_path}")
                                added_count += 1
                        elif line.startswith('~ ') and ('/api/' in line or '/v' in line or line.startswith('~ /')):
                            # 修改接口（去重）
                            api_path = line.replace('~ ', '').split()[0] if ' ' in line else line.replace('~ ', '')
                            if api_path.startswith('/') and api_path not in modified_apis:
                                modified_apis.add(api_path)
                                changed_apis.append(f"  🔄 修改: {api_path}")
                                modified_count += 1
                        # 不再处理删除接口、参数变更、字段变更等详细信息
                    
                    api_list_text = "\n".join(changed_apis) if changed_apis else "  （无接口变更）"
                    # 只统计新增和修改的接口数量
                    total_changes = added_count + modified_count
                    if total_changes == 0:
                        # 如果统计为0，尝试从 diff_content 行数估算
                        total_changes = len([l for l in lines if l.strip() and not l.strip().startswith('===')])
                    
                    # 生成飞书消息内容（与邮件格式保持一致）
                    summary_lines = [
                        f"模块: {module_name}",
                        f"变更时间: {created_at}",
                        f"📊 变更统计：",
                        f"  - 新增接口: {added_count} 个",
                        f"  - 修改接口: {modified_count} 个",
                        f"  - 变更总数: {total_changes} 处",
                    ]
                    
                    summary_text = "\n".join(summary_lines)
                    
                    # 生成 Prompt（与邮件使用相同的详细格式）
                    prompt_sections = []
                    
                    if added_apis:
                        prompt_sections.append("【新增接口 - 生成 API 和 JSDoc】")
                        prompt_sections.append("对于以下新增接口，请使用 MCP 工具查询接口详情，并生成对应的 API 函数和 JSDoc 注释：")
                        for api_path in sorted(added_apis):
                            prompt_sections.append(f"  - {api_path}")
                        prompt_sections.append("")
                        prompt_sections.append("操作步骤：")
                        prompt_sections.append("1. 使用 MCP 工具查询接口详情：")
                        prompt_sections.append(f"   - 先调用 mcp://gateway/docs/{module_name} 获取接口列表")
                        prompt_sections.append("   - 找到对应的接口，获取其 HTTP 方法（GET/POST/PUT/DELETE 等）")
                        prompt_sections.append(f"   - 调用 mcp://gateway/api/{module_name}/{{path}}/{{method}} 获取完整的接口定义")
                        prompt_sections.append("2. 根据接口定义生成：")
                        prompt_sections.append("   - TypeScript/JavaScript API 函数（包含请求参数类型、返回值类型）")
                        prompt_sections.append("   - 完整的 JSDoc 注释（包含 @param、@returns、@example 等）")
                        prompt_sections.append("   - 错误处理逻辑")
                        prompt_sections.append("")
                    
                    if modified_apis:
                        prompt_sections.append("【修改接口 - 更新对应逻辑】")
                        prompt_sections.append("对于以下修改接口，请使用 MCP 工具查询最新接口定义，并更新相关代码：")
                        for api_path in sorted(modified_apis):
                            prompt_sections.append(f"  - {api_path}")
                        prompt_sections.append("")
                        prompt_sections.append("操作步骤：")
                        prompt_sections.append("1. 使用 MCP 工具查询最新接口定义：")
                        prompt_sections.append(f"   - 调用 mcp://gateway/api/{module_name}/{{path}}/{{method}} 获取最新的接口定义")
                        prompt_sections.append("2. 对比旧代码和新定义，更新以下内容：")
                        prompt_sections.append("   - 更新请求参数类型和验证逻辑")
                        prompt_sections.append("   - 更新返回值类型和处理逻辑")
                        prompt_sections.append("   - 更新 JSDoc 注释")
                        prompt_sections.append("   - 检查并更新相关的业务逻辑代码")
                        prompt_sections.append("")
                    
                    prompt_text = "\n".join(prompt_sections) if prompt_sections else ""
                    
                    full_text = f"【API 变更通知】\n\n{summary_text}\n\n📋 变更的接口列表：\n{api_list_text}\n\n💡 使用 Cursor 自动修复：\n  1. 在 Cursor 中打开相关代码文件\n  2. 使用 MCP 工具获取变更详情：mcp://gateway/changes/{module_name}\n  3. 根据变更信息自动修改代码"
                    
                    if prompt_text:
                        full_text += f"\n\n{prompt_text}"
                    
                    full_text += "\n\n📝 查看完整变更详情：\n  请访问管理界面查看完整的变更日志和详细信息。"
                    
                    message = {
                        "msg_type": "text",
                        "content": {
                            "text": full_text
                        }
                    }
                    
                    success = await notification_service.send_feishu_webhook(
                        webhook_url=notification_address,
                        content=message
                    )
                    if success:
                        sent_count += 1
                        print(f"[手动通知] ✅ 飞书通知发送成功给 {subscriber_name}")
                    else:
                        failed_count += 1
                        error_msg = f"飞书通知发送失败（请查看上方日志了解详情）"
                        error_details.append(f"{subscriber_name} ({notification_type}): {error_msg}")
                        print(f"[手动通知] ❌ 飞书通知发送失败给 {subscriber_name}")
                else:
                    failed_count += 1
                    error_msg = f"未知的通知类型: {notification_type}"
                    error_details.append(f"{subscriber_name} ({notification_type}): {error_msg}")
                    print(f"[手动通知] ❌ 未知的通知类型: {notification_type}")
                        
            except Exception as e:
                failed_count += 1
                error_msg = f"{type(e).__name__}: {str(e)}"
                error_details.append(f"{subscriber.get('subscriber_name', 'unknown')} ({subscriber.get('notification_type', 'unknown')}): {error_msg}")
                print(f"[手动通知] ❌ 发送给 {subscriber.get('subscriber_name', 'unknown')} 失败: {e}")
                import traceback
                traceback.print_exc()
        
        if sent_count > 0:
            message = f"✅ 成功发送给 {sent_count} 个订阅者"
            if failed_count > 0:
                message += f"，{failed_count} 个失败"
                if error_details:
                    message += f"\n\n失败详情:\n" + "\n".join(f"  - {detail}" for detail in error_details)
            return {
                "success": True,
                "message": message
            }
        else:
            message = f"❌ 发送失败，所有 {len(subscribers)} 个订阅者都发送失败"
            if error_details:
                message += f"\n\n失败详情:\n" + "\n".join(f"  - {detail}" for detail in error_details)
            return {
                "success": False,
                "message": message
            }
            
    except Exception as e:
        return {
            "success": False,
            "message": f"❌ 发送通知失败: {str(e)}"
        }


def render_tasks_page():
    """渲染定时任务管理页面"""
    st.title("⏰ 定时任务管理")
    st.markdown("主动触发定时任务，测试服务发现和变更检测功能。")
    
    # 获取数据库路径
    db_path = get_database_path()
    
    try:
        # 初始化依赖
        db_repo = DatabaseRepository(db_path=db_path)
        from app.application.use_cases.get_all_modules import GetAllModulesUseCase
        get_all_uc = GetAllModulesUseCase(db_repo)
        
        # 获取所有模块
        modules = get_all_uc.execute()
        module_names = [m.name for m in modules] if modules else []
        
        # 配置信息
        with st.expander("⚙️ 定时任务配置", expanded=False):
            col1, col2 = st.columns(2)
            with col1:
                discovery_interval = settings.service_discovery_interval_minutes
                st.info(f"**服务发现间隔**: {discovery_interval} 分钟")
            with col2:
                detection_interval = settings.change_detection_interval_minutes
                st.info(f"**变更检测间隔**: {detection_interval} 分钟")
            
            st.markdown("💡 提示: 可在 `.env` 文件中修改 `SERVICE_DISCOVERY_INTERVAL_MINUTES` 和 `CHANGE_DETECTION_INTERVAL_MINUTES` 来调整间隔时间")
        
        st.divider()
        
        # 任务操作区域
        st.markdown("### 任务操作")
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            # 添加选项：是否在服务发现后自动执行变更检测
            auto_detect = st.checkbox("服务发现后自动检测变更", value=True, key="auto_detect_changes")
            
            if st.button("🔄 执行服务发现", type="primary", use_container_width=True):
                with st.spinner("正在执行服务发现..."):
                    result = asyncio.run(run_service_discovery_async(auto_detect_changes=auto_detect))
                    if result["success"]:
                        st.success(result["message"])
                        if "data" in result and "change_detection" in result["data"]:
                            cd_data = result["data"]["change_detection"]
                            st.info(f"检查了 {cd_data.get('checked_modules', 0)} 个模块，发现 {cd_data.get('changed_modules', 0)} 个变更")
                        st.rerun()
                    else:
                        st.error(result["message"])
        
        with col2:
            if st.button("🔍 执行变更检测", type="primary", use_container_width=True):
                with st.spinner("正在执行变更检测..."):
                    result = asyncio.run(run_change_detection_async())
                    if result["success"]:
                        st.success(result["message"])
                        if "data" in result:
                            data = result["data"]
                            if "change_detection" in data:
                                cd_data = data["change_detection"]
                                st.info(f"检查了 {cd_data.get('checked_modules', 0)} 个模块，发现 {cd_data.get('changed_modules', 0)} 个变更")
                        st.rerun()
                    else:
                        st.error(result["message"])
        
        with col3:
            if st.button("🚀 执行完整检查", type="primary", use_container_width=True):
                with st.spinner("正在执行完整检查（服务发现 + 变更检测）..."):
                    result = asyncio.run(run_full_check_async())
                    if result["success"]:
                        st.success(result["message"])
                        if "data" in result:
                            data = result["data"]
                            if "change_detection" in data:
                                cd_data = data["change_detection"]
                                st.info(f"检查了 {cd_data.get('checked_modules', 0)} 个模块，发现 {cd_data.get('changed_modules', 0)} 个变更")
                        st.rerun()
                    else:
                        st.error(result["message"])
        
        st.divider()
        
        # 单模块测试
        st.markdown("### 单模块测试")
        st.markdown("测试单个模块的变更检测功能。")
        
        if module_names:
            selected_module = st.selectbox(
                "选择要测试的模块",
                options=module_names,
                key="test_module_select"
            )
            
            if st.button("🧪 测试模块", type="secondary", use_container_width=True):
                with st.spinner(f"正在测试模块 {selected_module}..."):
                    result = asyncio.run(test_single_module_async(selected_module))
                    if result["success"]:
                        if result.get("has_changes", False):
                            st.success(f"✅ {result['message']} - 检测到变更")
                        else:
                            st.info(f"ℹ️ {result['message']} - 未检测到变更")
                    else:
                        st.error(result["message"])
        else:
            st.warning("⚠️ 暂无模块，请先在「模块管理」页面同步模块信息。")
        
        st.divider()
        
        # 任务状态和历史
        st.markdown("### 任务执行历史")
        st.info("💡 定时任务会在后台自动执行。手动触发的任务结果会显示在上方。")
        
        # 显示最近的变更日志
        if module_names:
            st.markdown("#### 最近的变更日志")
            selected_module_log = st.selectbox(
                "选择模块查看变更日志",
                options=["全部"] + module_names,
                key="change_log_module_select"
            )
            
            if selected_module_log == "全部":
                # 显示所有模块的变更日志数量
                log_data = []
                for module_name in module_names:
                    count = db_repo.get_change_logs_count(module_name)
                    if count > 0:
                        log_data.append({
                            "模块": module_name,
                            "变更次数": count
                        })
                
                if log_data:
                    import pandas as pd
                    df = pd.DataFrame(log_data)
                    st.dataframe(df, use_container_width=True, hide_index=True)
                else:
                    st.info("📭 暂无变更日志")
            else:
                # 显示指定模块的变更日志详情
                count = db_repo.get_change_logs_count(selected_module_log)
                if count > 0:
                    st.success(f"模块 {selected_module_log} 共有 {count} 条变更日志")
                    
                    # 获取变更日志详情
                    change_logs = db_repo.get_change_logs(selected_module_log)
                    
                    # 显示变更日志列表
                    for idx, log in enumerate(change_logs, 1):
                        with st.expander(f"📋 变更日志 #{idx} - {log['created_at']}", expanded=(idx == 1)):
                            # 显示变更详情
                            st.text_area(
                                "变更详情",
                                value=log['diff_content'],
                                height=300,
                                key=f"change_log_{log['id']}",
                                disabled=True
                            )
                            
                            # 手动发送通知按钮
                            if st.button("📧 发送给订阅者", key=f"send_notification_{log['id']}"):
                                with st.spinner("正在发送通知..."):
                                    result = asyncio.run(send_change_log_notification_async(
                                        selected_module_log,
                                        log['diff_content'],
                                        log['created_at']
                                    ))
                                    if result["success"]:
                                        st.success(result["message"])
                                    else:
                                        st.error(result["message"])
                else:
                    st.info(f"模块 {selected_module_log} 暂无变更日志")
    
    except FileNotFoundError as e:
        st.error(f"❌ 数据库文件未找到: {e}")
        st.info(f"💡 提示: 数据库路径应为 `{db_path}`")
    except Exception as e:
        st.error(f"❌ 加载失败: {e}")
        st.exception(e)
