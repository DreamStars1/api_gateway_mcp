"""通知服务

负责发送接口变动通知（邮件和飞书）。
"""

import asyncio
import json
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime
from typing import Any

import httpx
from aiolimiter import AsyncLimiter

from app.application.use_cases.build_notification_payload import BuildNotificationPayloadUseCase
from app.domain.models import NotificationPayload
from app.infrastructure.adapters.change_detector import ChangeDetector, ChangeReport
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
        smtp_from: str = "",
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
        self.payload_builder = BuildNotificationPayloadUseCase()

        # 初始化邮件发送限流器（每小时限制）
        # 使用 aiolimiter 实现令牌桶算法
        self._email_limiter = AsyncLimiter(
            max_rate=settings.email_rate_limit_max,
            time_period=3600.0 / settings.email_rate_limit_per_hour,  # 每小时补充速率
        )

    @staticmethod
    def _render_highlight_line(change: Any) -> str:
        """将单条变更高亮渲染为文本行。

        Args:
            change: 变更高亮对象，通常是 ``NotificationHighlight``。

        Returns:
            str: 可直接放入通知正文的单行摘要。
        """
        change_type_map = {"added": "新增", "removed": "删除", "modified": "修改", "other": "其它"}
        kind = change_type_map.get(str(getattr(change, "change_type", "") or ""), "其它")
        method = str(getattr(change, "method", "") or "").strip()
        path = str(getattr(change, "path", "") or "").strip()
        summary = str(getattr(change, "summary", "") or "").strip()
        prefix = f"[{kind}]"
        target = f"{method} {path}".strip() if (method or path) else ""
        if target and summary:
            return f"{prefix} {target} - {summary}"
        if target:
            return f"{prefix} {target}"
        return f"{prefix} {summary}" if summary else prefix

    def format_payload_for_email(self, payload: NotificationPayload) -> dict[str, str]:
        """按统一模板渲染邮件通知内容。

        Args:
            payload: 统一通知载荷。

        Returns:
            dict[str, str]: 邮件主题与正文，键为 ``subject`` / ``body``。
        """
        subject = (
            f"【API变更】{payload.project_name}/{payload.module_name} · "
            f"{payload.stats.model_dump().get('total', 0)}处"
        )
        stats = payload.stats.model_dump()
        highlight_lines = [self._render_highlight_line(item) for item in payload.highlights]
        if not highlight_lines:
            if payload.detail_quality in ("missing", "legacy_incomplete"):
                highlight_lines = ["[其它] 明细缺失：历史数据不完整或仅有统计信息，请查看完整详情。"]
            else:
                highlight_lines = ["[其它] 无接口级明细。"]

        body = (
            "您好，\n\n"
            f"项目: {payload.project_name}\n"
            f"模块: {payload.module_name}\n"
            f"时间: {payload.created_at or datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"来源: {payload.source}\n\n"
            "统计: "
            f"新增 {stats.get('added', 0)} | 删除 {stats.get('removed', 0)} | "
            f"修改 {stats.get('modified', 0)} | 其它 {stats.get('other', 0)}\n"
            f"{payload.priority_hint}\n\n"
            "关键变更（最多20条）：\n"
            + "\n".join(f"- {line}" for line in highlight_lines[:20])
            + "\n\n"
            f"日志ID: {payload.change_log_id}\n"
            f"查看完整明细: {payload.detail_url or '请访问管理界面'}\n"
        )
        return {"subject": subject, "body": body}

    def format_payload_for_feishu(self, payload: NotificationPayload) -> dict[str, Any]:
        """按统一模板渲染飞书文本消息。

        Args:
            payload: 统一通知载荷。

        Returns:
            dict[str, Any]: 飞书 webhook 文本消息体。
        """
        stats = payload.stats.model_dump()
        highlight_lines = [self._render_highlight_line(item) for item in payload.highlights]
        if not highlight_lines:
            if payload.detail_quality in ("missing", "legacy_incomplete"):
                highlight_lines = ["[其它] 明细缺失：历史数据不完整或仅有统计信息，请查看完整详情。"]
            else:
                highlight_lines = ["[其它] 无接口级明细。"]

        text = (
            f"【API变更】{payload.project_name}/{payload.module_name} · {stats.get('total', 0)}处\n\n"
            f"项目: {payload.project_name}\n"
            f"模块: {payload.module_name}\n"
            f"时间: {payload.created_at or datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"来源: {payload.source}\n"
            "统计: "
            f"新增 {stats.get('added', 0)} | 删除 {stats.get('removed', 0)} | "
            f"修改 {stats.get('modified', 0)} | 其它 {stats.get('other', 0)}\n"
            f"{payload.priority_hint}\n\n"
            "关键变更（最多20条）：\n"
            + "\n".join(f"- {line}" for line in highlight_lines[:20])
            + "\n\n"
            f"日志ID: {payload.change_log_id}\n"
            f"查看完整明细: {payload.detail_url or '请访问管理界面'}"
        )
        return {"msg_type": "text", "content": {"text": text}}

    def format_for_email(
        self,
        report: ChangeReport,
        module_name: str,
        project_name: str | None = None,
        summary_only: bool = True,
    ) -> dict[str, str]:
        """将变更报告格式化为邮件内容

        Args:
            report: 变更报告
            module_name: 模块名
            project_name: 项目名，为空时使用 default 资源路径
            summary_only: 兼容旧调用方保留字段，当前统一走摘要模板。

        Returns:
            Dict[str, str]: 包含 subject 和 body 的字典
        """
        proj_display = project_name if project_name else settings.default_project_name
        payload = self.payload_builder.execute(
            project_name=proj_display,
            module_name=module_name,
            change_log_id=0,
            source="auto_detection",
            created_at="",
            change_report_json=json.dumps(report.to_dict(), ensure_ascii=False),
        )
        email_content = self.format_payload_for_email(payload)

        _ = summary_only
        return email_content

    def format_for_feishu(
        self,
        report: ChangeReport,
        module_name: str,
        project_name: str | None = None,
    ) -> dict[str, Any]:
        """将变更报告格式化为飞书消息内容

        Args:
            report: 变更报告
            module_name: 模块名
            project_name: 项目名，为空时使用 default 资源路径

        Returns:
            Dict[str, Any]: 飞书消息格式
        """
        proj_display = project_name if project_name else settings.default_project_name
        payload = self.payload_builder.execute(
            project_name=proj_display,
            module_name=module_name,
            change_log_id=0,
            source="auto_detection",
            created_at="",
            change_report_json=json.dumps(report.to_dict(), ensure_ascii=False),
        )
        feishu_payload = self.format_payload_for_feishu(payload)

        return feishu_payload

    async def send_email(
        self, to: str, subject: str, body: str, max_retries: int = 3, retry_delay: float = 2.0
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
        self, to: str, subject: str, body: str, max_retries: int = 3, retry_delay: float = 2.0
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
        last_error: BaseException | None = None

        for attempt in range(1, max_retries + 1):
            try:
                if attempt > 1:
                    print(f"[邮件通知] 重试第 {attempt} 次（共 {max_retries} 次）...")
                    await asyncio.sleep(retry_delay)

                # 打印配置信息（隐藏密码）
                print(f"[邮件通知] 开始发送邮件 (尝试 {attempt}/{max_retries})")
                print("[邮件通知] SMTP 配置:")
                print(f"  - Host: {self.smtp_host}")
                print(f"  - Port: {self.smtp_port}")
                print(f"  - User: {self.smtp_user if self.smtp_user else '(未配置)'}")
                print(f"  - Password: {'已配置' if self.smtp_password else '(未配置)'}")
                print(f"  - From: {self.smtp_from if self.smtp_from else '(使用 User)'}")
                print(f"[邮件通知] 收件人: {to}")
                print(f"[邮件通知] 主题: {subject}")

                # 检查必要的配置
                if not self.smtp_host or self.smtp_host == "localhost":
                    print("[邮件通知] ⚠️ 警告: SMTP Host 为 localhost，可能无法发送邮件")

                if not self.smtp_user:
                    print("[邮件通知] ⚠️ 警告: SMTP User 未配置，可能无法登录")

                if not self.smtp_password:
                    print("[邮件通知] ⚠️ 警告: SMTP Password 未配置，可能无法登录")

                msg = MIMEMultipart()
                from_addr = self.smtp_from or self.smtp_user
                if not from_addr:
                    raise ValueError("发件人地址未配置（smtp_from 和 smtp_user 都为空）")

                msg["From"] = from_addr
                msg["To"] = to
                msg["Subject"] = subject

                msg.attach(MIMEText(body, "plain", "utf-8"))

                print(f"[邮件通知] 正在连接 SMTP 服务器 {self.smtp_host}:{self.smtp_port}...")
                # 使用 timeout 参数避免长时间等待
                server = smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=30)
                try:
                    # 设置调试级别（可选，用于详细日志）
                    # server.set_debuglevel(1)

                    if self.smtp_user and self.smtp_password:
                        print("[邮件通知] 启用 TLS...")
                        server.starttls()
                        print("[邮件通知] 正在登录...")
                        server.login(self.smtp_user, self.smtp_password)
                        print("[邮件通知] 登录成功")
                    else:
                        print("[邮件通知] 跳过登录（未配置用户名或密码）")

                    print("[邮件通知] 正在发送邮件...")
                    # 使用 sendmail 而不是 send_message，更稳定
                    server.sendmail(from_addr, [to], msg.as_string())
                    print("[邮件通知] ✅ 邮件发送成功")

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
                print("[邮件通知] 请检查 SMTP 用户名和密码是否正确")
                # 认证失败不需要重试
                return False

            except smtplib.SMTPConnectError as e:
                last_error = e
                print(f"[邮件通知] ❌ 连接失败: {e}")
                print("[邮件通知] 请检查 SMTP 服务器地址和端口是否正确")
                if attempt < max_retries:
                    print(f"[邮件通知] 将在 {retry_delay} 秒后重试...")
                    continue
                return False

            except smtplib.SMTPServerDisconnected as e:
                last_error = e
                print(f"[邮件通知] ❌ 服务器断开连接: {e}")
                print("[邮件通知] 可能原因: 发送频率限制、连接超时、服务器主动关闭")
                if attempt < max_retries:
                    print(f"[邮件通知] 将在 {retry_delay} 秒后重试...")
                    continue
                return False

            except smtplib.SMTPDataError as e:
                last_error = e
                print(f"[邮件通知] ❌ 数据错误: {e}")
                print("[邮件通知] 可能原因: 邮件内容格式问题、收件人地址无效")
                # 数据错误通常不需要重试
                return False

            except smtplib.SMTPException as e:
                last_error = e
                error_code = getattr(e, "smtp_code", None)
                error_msg = getattr(e, "smtp_error", None)
                print(f"[邮件通知] ❌ SMTP 错误: {e}")
                if error_code:
                    print(f"[邮件通知] SMTP 错误码: {error_code}")
                if error_msg:
                    print(f"[邮件通知] SMTP 错误信息: {error_msg}")

                # 检查是否是连接关闭错误
                if "(-1, b'\\x00\\x00\\x00')" in str(e) or error_code == -1:
                    print("[邮件通知] 检测到连接关闭错误，可能是发送频率限制")
                    print("[邮件通知] 建议: 增加发送间隔，或检查邮箱发送频率限制")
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

                print("[邮件通知] 错误堆栈:")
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

    async def send_feishu_webhook(self, webhook_url: str, content: dict[str, Any]) -> bool:
        """发送飞书 Webhook 通知

        Args:
            webhook_url: 飞书 Webhook URL
            content: 消息内容

        Returns:
            bool: 是否发送成功
        """
        try:
            print("[飞书通知] 开始发送飞书通知")
            print(
                f"[飞书通知] Webhook URL: {webhook_url[:50]}..."
                if len(webhook_url) > 50
                else f"[飞书通知] Webhook URL: {webhook_url}"
            )
            print(f"[飞书通知] 消息类型: {content.get('msg_type', 'unknown')}")

            if not webhook_url or not webhook_url.startswith("http"):
                raise ValueError(f"无效的 Webhook URL: {webhook_url}")

            async with httpx.AsyncClient(trust_env=False) as client:
                print("[飞书通知] 正在发送 HTTP POST 请求...")
                response = await client.post(webhook_url, json=content, timeout=10.0)
                print(f"[飞书通知] HTTP 状态码: {response.status_code}")

                response.raise_for_status()

                # 尝试解析响应
                try:
                    result = response.json()
                    print(f"[飞书通知] 响应内容: {result}")
                    # 飞书 Webhook 成功响应通常包含 code: 0
                    if result.get("code") == 0:
                        print("[飞书通知] ✅ 飞书通知发送成功")
                        return True
                    else:
                        print(
                            f"[飞书通知] ⚠️ 飞书返回非零 code: {result.get('code')}, msg: {result.get('msg')}"
                        )
                        return False
                except Exception:
                    # 如果响应不是 JSON，也认为成功（某些 Webhook 可能返回空响应）
                    print(f"[飞书通知] ✅ 飞书通知发送成功（HTTP {response.status_code}）")
                    return True

        except httpx.ConnectError as e:
            print(f"[飞书通知] ❌ 连接失败: {e}")
            print("[飞书通知] 请检查 Webhook URL 是否正确，网络是否可达")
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

            print("[飞书通知] 错误堆栈:")
            traceback.print_exc()
            return False

    async def notify_subscribers(
        self,
        module_name: str,
        report: ChangeReport,
        subscribers: list[dict[str, Any]],
        project_name: str | None = None,
        send_interval: float = 1.0,
    ) -> dict[str, int]:
        """通知所有订阅者

        Args:
            module_name: 模块名
            report: 变更报告
            subscribers: 订阅者列表
            project_name: 项目名，为空时使用 default 资源路径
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
                email_content = self.format_for_email(
                    report, module_name, project_name=project_name
                )
                if await self.send_email(address, email_content["subject"], email_content["body"]):
                    email_sent += 1

            elif notification_type == "feishu":
                feishu_content = self.format_for_feishu(
                    report, module_name, project_name=project_name
                )
                if await self.send_feishu_webhook(address, feishu_content):
                    feishu_sent += 1

        return {
            "email_sent": email_sent,
            "feishu_sent": feishu_sent,
            "total_sent": email_sent + feishu_sent,
        }
