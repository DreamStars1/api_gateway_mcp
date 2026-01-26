"""通知服务

负责发送接口变动通知（邮件和飞书）。
"""
from typing import Dict, Any, List
import asyncio
import httpx
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from aiolimiter import AsyncLimiter

from app.infrastructure.adapters.change_detector import ChangeReport, ChangeDetector
from app.infrastructure.config import settings


class NotificationService:
    """通知服务
    
    使用策略模式实现不同通知方式（邮件、飞书等）。
    """
    
    def __init__(
        self,
        smtp_host: str = "localhost",
        smtp_port: int = 587,
        smtp_user: str = "",
        smtp_password: str = "",
        smtp_from: str = ""
    ):
        """初始化通知服务
        
        Args:
            smtp_host: SMTP 服务器地址
            smtp_port: SMTP 服务器端口
            smtp_user: SMTP 用户名
            smtp_password: SMTP 密码
            smtp_from: 发件人邮箱地址
        """
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.smtp_user = smtp_user
        self.smtp_password = smtp_password
        self.smtp_from = smtp_from
        self.detector = ChangeDetector()
        
        # 初始化邮件发送限流器（每小时限制）
        # 使用 aiolimiter 实现令牌桶算法
        self._email_limiter = AsyncLimiter(
            max_rate=settings.email_rate_limit_max,
            time_period=3600.0 / settings.email_rate_limit_per_hour  # 每小时补充速率
        )
    
    def format_for_email(self, report: ChangeReport, module_name: str, summary_only: bool = True) -> Dict[str, str]:
        """将变更报告格式化为邮件内容
        
        Args:
            report: 变更报告
            module_name: 模块名
            summary_only: 是否只发送摘要（接口列表），不发送完整详情，默认 True
            
        Returns:
            Dict[str, str]: 包含 subject 和 body 的字典
        """
        # 生成主题（包含变更统计）
        change_count = report.summary.get("total_changes", 0)
        subject = f"【API 变更通知】模块 {module_name} 发生 {change_count} 处接口变动"
        
        # 提取变更的接口列表（只包含新增和修改的接口）
        changed_apis = []
        added_api_paths = []  # 用于生成 Prompt
        modified_api_paths = []  # 用于生成 Prompt
        
        # 新增接口（去重，只显示唯一的接口路径）
        added_api_paths_set = set()
        for api_path in report.added_apis:
            if api_path and api_path not in added_api_paths_set:
                added_api_paths_set.add(api_path)
        
        # 按字母顺序排序并添加到列表
        for api_path in sorted(added_api_paths_set):
            changed_apis.append(f"  ✅ 新增: {api_path}")
            added_api_paths.append(api_path)
        
        # 修改接口（去重，只显示唯一的接口路径）
        modified_api_paths_set = set()
        for change in report.modified_apis:
            api_path = change.get('path', change.get('change_path', ''))
            if api_path and api_path != 'unknown':
                modified_api_paths_set.add(api_path)
        
        # 按字母顺序排序并添加到列表
        for api_path in sorted(modified_api_paths_set):
            changed_apis.append(f"  🔄 修改: {api_path}")
            modified_api_paths.append(api_path)
        
        # 不再展示删除接口、参数变更、字段变更等详细信息
        # 只保留新增和修改的接口路径列表
        
        # 生成 Prompt
        prompt_sections = []
        
        if added_api_paths:
            prompt_sections.append("【新增接口 - 生成 API 和 JSDoc】")
            prompt_sections.append("对于以下新增接口，请使用 MCP 工具查询接口详情，并生成对应的 API 函数和 JSDoc 注释：")
            for api_path in sorted(added_api_paths):
                prompt_sections.append(f"  - {api_path}")
            prompt_sections.append("")
            prompt_sections.append("操作步骤：")
            prompt_sections.append("1. 使用 MCP 工具查询接口详情：")
            prompt_sections.append("   - 先调用 mcp://gateway/docs/{module_name} 获取接口列表")
            prompt_sections.append("   - 找到对应的接口，获取其 HTTP 方法（GET/POST/PUT/DELETE 等）")
            prompt_sections.append("   - 调用 mcp://gateway/api/{module_name}/{path}/{method} 获取完整的接口定义")
            prompt_sections.append("2. 根据接口定义生成：")
            prompt_sections.append("   - TypeScript/JavaScript API 函数（包含请求参数类型、返回值类型）")
            prompt_sections.append("   - 完整的 JSDoc 注释（包含 @param、@returns、@example 等）")
            prompt_sections.append("   - 错误处理逻辑")
            prompt_sections.append("")
        
        if modified_api_paths:
            prompt_sections.append("【修改接口 - 更新对应逻辑】")
            prompt_sections.append("对于以下修改接口，请使用 MCP 工具查询最新接口定义，并更新相关代码：")
            for api_path in sorted(modified_api_paths):
                prompt_sections.append(f"  - {api_path}")
            prompt_sections.append("")
            prompt_sections.append("操作步骤：")
            prompt_sections.append("1. 使用 MCP 工具查询最新接口定义：")
            prompt_sections.append("   - 调用 mcp://gateway/api/{module_name}/{path}/{method} 获取最新的接口定义")
            prompt_sections.append("2. 对比旧代码和新定义，更新以下内容：")
            prompt_sections.append("   - 更新请求参数类型和验证逻辑")
            prompt_sections.append("   - 更新返回值类型和处理逻辑")
            prompt_sections.append("   - 更新 JSDoc 注释")
            prompt_sections.append("   - 检查并更新相关的业务逻辑代码")
            prompt_sections.append("")
        
        prompt_text = "\n".join(prompt_sections) if prompt_sections else ""
        
        # 构建邮件正文
        if summary_only:
            # 只发送接口列表摘要
            api_list_text = "\n".join(changed_apis) if changed_apis else "  （无接口变更）"
            
            body = f"""
您好，

检测到模块 {module_name} 的 API 接口发生变更。

📊 变更统计：
  - 新增接口: {report.summary.get('added_apis', 0)} 个
  - 删除接口: {report.summary.get('removed_apis', 0)} 个
  - 修改接口: {report.summary.get('modified_apis', 0)} 个
  - 参数变更: {report.summary.get('added_parameters', 0) + report.summary.get('removed_parameters', 0)} 处
  - 字段变更: {report.summary.get('added_fields', 0) + report.summary.get('removed_fields', 0)} 处
  - 变更总数: {change_count} 处

📋 变更的接口列表：
{api_list_text}

💡 使用 Cursor 自动修复：
  1. 在 Cursor 中打开相关代码文件
  2. 使用 MCP 工具获取变更详情：mcp://gateway/changes/{{module_name}}
  3. 根据变更信息自动修改代码

{prompt_text}

📝 查看完整变更详情：
  请访问管理界面查看完整的变更日志和详细信息。

此致
API Gateway MCP Server
            """.strip()
        else:
            # 发送完整详情（保留原有逻辑）
            text_content = self.detector.format_to_text(report)
            body = f"""
您好，

检测到模块 {module_name} 的 API 接口发生变更，详情如下：

{text_content}

请及时检查并更新相关代码。

此致
API Gateway MCP Server
            """.strip()
        
        return {"subject": subject, "body": body}
    
    def format_for_feishu(self, report: ChangeReport, module_name: str) -> Dict[str, Any]:
        """将变更报告格式化为飞书消息内容
        
        Args:
            report: 变更报告
            module_name: 模块名
            
        Returns:
            Dict[str, Any]: 飞书消息格式
        """
        # 使用与邮件相同的格式化逻辑，确保内容一致
        # 提取变更的接口列表（只包含新增和修改的接口）
        changed_apis = []
        added_api_paths = []  # 用于生成 Prompt
        modified_api_paths = []  # 用于生成 Prompt
        
        # 新增接口（去重，只显示唯一的接口路径）
        added_api_paths_set = set()
        for api_path in report.added_apis:
            if api_path and api_path not in added_api_paths_set:
                added_api_paths_set.add(api_path)
        
        # 按字母顺序排序并添加到列表
        for api_path in sorted(added_api_paths_set):
            changed_apis.append(f"  ✅ 新增: {api_path}")
            added_api_paths.append(api_path)
        
        # 修改接口（去重，只显示唯一的接口路径）
        modified_api_paths_set = set()
        for change in report.modified_apis:
            api_path = change.get('path', change.get('change_path', ''))
            if api_path and api_path != 'unknown':
                modified_api_paths_set.add(api_path)
        
        # 按字母顺序排序并添加到列表
        for api_path in sorted(modified_api_paths_set):
            changed_apis.append(f"  🔄 修改: {api_path}")
            modified_api_paths.append(api_path)
        
        # 生成统计信息（与邮件保持一致）
        change_count = report.summary.get('total_changes', 0)
        summary_lines = [
            f"模块: {module_name}",
            f"📊 变更统计：",
            f"  - 新增接口: {report.summary.get('added_apis', 0)} 个",
            f"  - 删除接口: {report.summary.get('removed_apis', 0)} 个",
            f"  - 修改接口: {report.summary.get('modified_apis', 0)} 个",
            f"  - 参数变更: {report.summary.get('added_parameters', 0) + report.summary.get('removed_parameters', 0)} 处",
            f"  - 字段变更: {report.summary.get('added_fields', 0) + report.summary.get('removed_fields', 0)} 处",
            f"  - 变更总数: {change_count} 处",
        ]
        
        summary_text = "\n".join(summary_lines)
        
        # 接口列表
        api_list_text = "\n".join(changed_apis) if changed_apis else "  （无接口变更）"
        
        # 生成 Prompt（与邮件使用相同的详细格式）
        prompt_sections = []
        
        if added_api_paths:
            prompt_sections.append("【新增接口 - 生成 API 和 JSDoc】")
            prompt_sections.append("对于以下新增接口，请使用 MCP 工具查询接口详情，并生成对应的 API 函数和 JSDoc 注释：")
            for api_path in sorted(added_api_paths):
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
        
        if modified_api_paths:
            prompt_sections.append("【修改接口 - 更新对应逻辑】")
            prompt_sections.append("对于以下修改接口，请使用 MCP 工具查询最新接口定义，并更新相关代码：")
            for api_path in sorted(modified_api_paths):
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
        
        # 构建飞书消息（与邮件格式保持一致）
        full_text = f"【API 变更通知】\n\n{summary_text}\n\n📋 变更的接口列表：\n{api_list_text}\n\n💡 使用 Cursor 自动修复：\n  1. 在 Cursor 中打开相关代码文件\n  2. 使用 MCP 工具获取变更详情：mcp://gateway/changes/{module_name}\n  3. 根据变更信息自动修改代码"
        
        if prompt_text:
            full_text += f"\n\n{prompt_text}"
        
        full_text += "\n\n📝 查看完整变更详情：\n  请访问管理界面查看完整的变更日志和详细信息。"
        
        return {
            "msg_type": "text",
            "content": {
                "text": full_text
            }
        }
    
    async def send_email(
        self,
        to: str,
        subject: str,
        body: str,
        max_retries: int = 3,
        retry_delay: float = 2.0
    ) -> bool:
        """发送邮件通知（带限流和重试机制）
        
        Args:
            to: 收件人邮箱
            subject: 邮件主题
            body: 邮件正文
            max_retries: 最大重试次数，默认 3
            retry_delay: 重试延迟（秒），默认 2.0
            
        Returns:
            bool: 是否发送成功
        """
        # 使用限流器，避免发送频率过高
        async with self._email_limiter:
            return await self._send_email_internal(to, subject, body, max_retries, retry_delay)
    
    async def _send_email_internal(
        self,
        to: str,
        subject: str,
        body: str,
        max_retries: int = 3,
        retry_delay: float = 2.0
    ) -> bool:
        """发送邮件通知（带重试机制）
        
        Args:
            to: 收件人邮箱
            subject: 邮件主题
            body: 邮件正文
            max_retries: 最大重试次数，默认 3
            retry_delay: 重试延迟（秒），默认 2.0
            
        Returns:
            bool: 是否发送成功
        """
        last_error = None
        
        for attempt in range(1, max_retries + 1):
            try:
                if attempt > 1:
                    print(f"[邮件通知] 重试第 {attempt} 次（共 {max_retries} 次）...")
                    await asyncio.sleep(retry_delay)
                
                # 打印配置信息（隐藏密码）
                print(f"[邮件通知] 开始发送邮件 (尝试 {attempt}/{max_retries})")
                print(f"[邮件通知] SMTP 配置:")
                print(f"  - Host: {self.smtp_host}")
                print(f"  - Port: {self.smtp_port}")
                print(f"  - User: {self.smtp_user if self.smtp_user else '(未配置)'}")
                print(f"  - Password: {'已配置' if self.smtp_password else '(未配置)'}")
                print(f"  - From: {self.smtp_from if self.smtp_from else '(使用 User)'}")
                print(f"[邮件通知] 收件人: {to}")
                print(f"[邮件通知] 主题: {subject}")
                
                # 检查必要的配置
                if not self.smtp_host or self.smtp_host == "localhost":
                    print(f"[邮件通知] ⚠️ 警告: SMTP Host 为 localhost，可能无法发送邮件")
                
                if not self.smtp_user:
                    print(f"[邮件通知] ⚠️ 警告: SMTP User 未配置，可能无法登录")
                
                if not self.smtp_password:
                    print(f"[邮件通知] ⚠️ 警告: SMTP Password 未配置，可能无法登录")
                
                msg = MIMEMultipart()
                from_addr = self.smtp_from or self.smtp_user
                if not from_addr:
                    raise ValueError("发件人地址未配置（smtp_from 和 smtp_user 都为空）")
                
                msg['From'] = from_addr
                msg['To'] = to
                msg['Subject'] = subject
                
                msg.attach(MIMEText(body, 'plain', 'utf-8'))
                
                print(f"[邮件通知] 正在连接 SMTP 服务器 {self.smtp_host}:{self.smtp_port}...")
                # 使用 timeout 参数避免长时间等待
                server = smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=30)
                try:
                    # 设置调试级别（可选，用于详细日志）
                    # server.set_debuglevel(1)
                    
                    if self.smtp_user and self.smtp_password:
                        print(f"[邮件通知] 启用 TLS...")
                        server.starttls()
                        print(f"[邮件通知] 正在登录...")
                        server.login(self.smtp_user, self.smtp_password)
                        print(f"[邮件通知] 登录成功")
                    else:
                        print(f"[邮件通知] 跳过登录（未配置用户名或密码）")
                    
                    print(f"[邮件通知] 正在发送邮件...")
                    # 使用 sendmail 而不是 send_message，更稳定
                    server.sendmail(from_addr, [to], msg.as_string())
                    print(f"[邮件通知] ✅ 邮件发送成功")
                    
                    # 邮件发送成功后立即返回，忽略后续的连接关闭错误
                    return True
                finally:
                    # 尝试优雅关闭连接，忽略关闭时的错误
                    try:
                        server.quit()
                    except (smtplib.SMTPServerDisconnected, smtplib.SMTPException, Exception):
                        # 连接关闭错误不影响邮件发送成功的判断
                        # 邮件已经成功发送，这里的错误可以忽略
                        pass
                
            except smtplib.SMTPAuthenticationError as e:
                last_error = e
                print(f"[邮件通知] ❌ 认证失败: {e}")
                print(f"[邮件通知] 请检查 SMTP 用户名和密码是否正确")
                # 认证失败不需要重试
                return False
                
            except smtplib.SMTPConnectError as e:
                last_error = e
                print(f"[邮件通知] ❌ 连接失败: {e}")
                print(f"[邮件通知] 请检查 SMTP 服务器地址和端口是否正确")
                if attempt < max_retries:
                    print(f"[邮件通知] 将在 {retry_delay} 秒后重试...")
                    continue
                return False
                
            except smtplib.SMTPServerDisconnected as e:
                last_error = e
                print(f"[邮件通知] ❌ 服务器断开连接: {e}")
                print(f"[邮件通知] 可能原因: 发送频率限制、连接超时、服务器主动关闭")
                if attempt < max_retries:
                    print(f"[邮件通知] 将在 {retry_delay} 秒后重试...")
                    continue
                return False
                
            except smtplib.SMTPDataError as e:
                last_error = e
                print(f"[邮件通知] ❌ 数据错误: {e}")
                print(f"[邮件通知] 可能原因: 邮件内容格式问题、收件人地址无效")
                # 数据错误通常不需要重试
                return False
                
            except smtplib.SMTPException as e:
                last_error = e
                error_code = getattr(e, 'smtp_code', None)
                error_msg = getattr(e, 'smtp_error', None)
                print(f"[邮件通知] ❌ SMTP 错误: {e}")
                if error_code:
                    print(f"[邮件通知] SMTP 错误码: {error_code}")
                if error_msg:
                    print(f"[邮件通知] SMTP 错误信息: {error_msg}")
                
                # 检查是否是连接关闭错误
                if "(-1, b'\\x00\\x00\\x00')" in str(e) or error_code == -1:
                    print(f"[邮件通知] 检测到连接关闭错误，可能是发送频率限制")
                    print(f"[邮件通知] 建议: 增加发送间隔，或检查邮箱发送频率限制")
                    if attempt < max_retries:
                        # 连接关闭错误，增加延迟时间
                        delay = retry_delay * attempt
                        print(f"[邮件通知] 将在 {delay} 秒后重试（延迟递增）...")
                        await asyncio.sleep(delay)
                        continue
                
                if attempt < max_retries:
                    print(f"[邮件通知] 将在 {retry_delay} 秒后重试...")
                    continue
                return False
                
            except (ConnectionError, OSError) as e:
                last_error = e
                print(f"[邮件通知] ❌ 网络错误: {type(e).__name__}: {e}")
                if attempt < max_retries:
                    print(f"[邮件通知] 将在 {retry_delay} 秒后重试...")
                    continue
                return False
                
            except Exception as e:
                last_error = e
                print(f"[邮件通知] ❌ 发送邮件失败: {type(e).__name__}: {e}")
                import traceback
                print(f"[邮件通知] 错误堆栈:")
                traceback.print_exc()
                if attempt < max_retries:
                    print(f"[邮件通知] 将在 {retry_delay} 秒后重试...")
                    continue
                return False
        
        # 所有重试都失败
        print(f"[邮件通知] ❌ 所有 {max_retries} 次尝试都失败")
        if last_error:
            print(f"[邮件通知] 最后一次错误: {type(last_error).__name__}: {last_error}")
        return False
    
    async def send_feishu_webhook(
        self,
        webhook_url: str,
        content: Dict[str, Any]
    ) -> bool:
        """发送飞书 Webhook 通知
        
        Args:
            webhook_url: 飞书 Webhook URL
            content: 消息内容
            
        Returns:
            bool: 是否发送成功
        """
        try:
            print(f"[飞书通知] 开始发送飞书通知")
            print(f"[飞书通知] Webhook URL: {webhook_url[:50]}..." if len(webhook_url) > 50 else f"[飞书通知] Webhook URL: {webhook_url}")
            print(f"[飞书通知] 消息类型: {content.get('msg_type', 'unknown')}")
            
            if not webhook_url or not webhook_url.startswith("http"):
                raise ValueError(f"无效的 Webhook URL: {webhook_url}")
            
            async with httpx.AsyncClient(trust_env=False) as client:
                print(f"[飞书通知] 正在发送 HTTP POST 请求...")
                response = await client.post(
                    webhook_url,
                    json=content,
                    timeout=10.0
                )
                print(f"[飞书通知] HTTP 状态码: {response.status_code}")
                
                response.raise_for_status()
                
                # 尝试解析响应
                try:
                    result = response.json()
                    print(f"[飞书通知] 响应内容: {result}")
                    # 飞书 Webhook 成功响应通常包含 code: 0
                    if result.get("code") == 0:
                        print(f"[飞书通知] ✅ 飞书通知发送成功")
                        return True
                    else:
                        print(f"[飞书通知] ⚠️ 飞书返回非零 code: {result.get('code')}, msg: {result.get('msg')}")
                        return False
                except Exception:
                    # 如果响应不是 JSON，也认为成功（某些 Webhook 可能返回空响应）
                    print(f"[飞书通知] ✅ 飞书通知发送成功（HTTP {response.status_code}）")
                    return True
                    
        except httpx.ConnectError as e:
            print(f"[飞书通知] ❌ 连接失败: {e}")
            print(f"[飞书通知] 请检查 Webhook URL 是否正确，网络是否可达")
            return False
        except httpx.HTTPStatusError as e:
            print(f"[飞书通知] ❌ HTTP 错误: {e.response.status_code}")
            print(f"[飞书通知] 响应内容: {e.response.text[:200]}")
            return False
        except httpx.RequestError as e:
            print(f"[飞书通知] ❌ 请求失败: {e}")
            return False
        except Exception as e:
            print(f"[飞书通知] ❌ 发送飞书通知失败: {type(e).__name__}: {e}")
            import traceback
            print(f"[飞书通知] 错误堆栈:")
            traceback.print_exc()
            return False
    
    async def notify_subscribers(
        self,
        module_name: str,
        report: ChangeReport,
        subscribers: List[Dict[str, Any]],
        send_interval: float = 1.0
    ) -> Dict[str, int]:
        """通知所有订阅者
        
        Args:
            module_name: 模块名
            report: 变更报告
            subscribers: 订阅者列表
            send_interval: 发送间隔（秒），避免频率限制，默认 1.0
            
        Returns:
            Dict[str, int]: 通知结果统计，包含 email_sent 和 feishu_sent
        """
        email_sent = 0
        feishu_sent = 0
        
        for idx, subscriber in enumerate(subscribers, 1):
            notification_type = subscriber["notification_type"]
            address = subscriber["notification_address"]
            
            # 在发送多个订阅者时，添加间隔避免频率限制
            if idx > 1:
                print(f"[通知服务] 等待 {send_interval} 秒后发送下一个订阅者（避免频率限制）...")
                await asyncio.sleep(send_interval)
            
            if notification_type == "email":
                email_content = self.format_for_email(report, module_name)
                if await self.send_email(address, email_content["subject"], email_content["body"]):
                    email_sent += 1
            
            elif notification_type == "feishu":
                feishu_content = self.format_for_feishu(report, module_name)
                if await self.send_feishu_webhook(address, feishu_content):
                    feishu_sent += 1
        
        return {
            "email_sent": email_sent,
            "feishu_sent": feishu_sent,
            "total_sent": email_sent + feishu_sent
        }
