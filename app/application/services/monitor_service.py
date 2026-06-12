"""监控服务

负责定时执行服务发现和变更检测，并在检测到变更时发送通知。
"""

import hashlib
import json
from typing import Any

import httpx
from app.application.decorators.log_task import log_task
from app.application.doc_registry import StrategyRegistry
from app.application.doc_sources.base import DocSourceConfig
from app.infrastructure.adapters.change_detector import ChangeDetector, ChangeReport
from app.infrastructure.adapters.database_repo import DatabaseRepository
from app.infrastructure.adapters.notification_service import NotificationService
from app.infrastructure.adapters.service_discovery import ServiceDiscovery
from app.domain.models.log_entry import LogCategory, LogStatus
from app.domain.ports.log_repository import LogRepository


class MonitorService:
    """监控服务

    负责定时执行服务发现和变更检测，并在检测到变更时发送通知。
    """

    def __init__(
        self,
        base_url: str,
        db_repo: DatabaseRepository,
        notification_service: NotificationService,
        project_name: str = "default",
        doc_source_type: str = "swagger_resources",
        openapi_url: str = "",
        default_module_name: str = "default",
        log_repo: LogRepository | None = None,
    ):
        """初始化监控服务

        Args:
            base_url: 文档服务基础 URL
            db_repo: 数据库仓库实例
            notification_service: 通知服务实例
            project_name: 项目名
            doc_source_type: 文档来源类型（swagger_resources/openapi_json）
            openapi_url: openapi.json 地址
            default_module_name: openapi_json 默认模块名
        """
        self.base_url = base_url
        self.db_repo = db_repo
        self.notification_service = notification_service
        self.project_name = project_name
        self.doc_source_type = doc_source_type
        self.openapi_url = openapi_url
        self.default_module_name = default_module_name
        self.log_repo = log_repo
        self.registry = StrategyRegistry()
        self.service_discovery = ServiceDiscovery(base_url=base_url, db_repo=db_repo)
        self.service_discovery.configure_source(
            doc_source_type=self.doc_source_type,
            openapi_url=self.openapi_url,
            default_module_name=self.default_module_name,
            project_name=self.project_name,
        )
        self.change_detector = ChangeDetector()

    @log_task(
        category=LogCategory.SCHEDULED_TASK,
        name="service_discovery",
        context_fn=lambda self, *_args, **_kwargs: {"project_name": self.project_name},
    )
    async def run_service_discovery(self, auto_detect_changes: bool = True) -> dict[str, Any]:
        """执行服务发现

        通过配置的文档源发现模块列表，并同步到数据库；默认在发现后立即执行变更检测，
        以便与独立定时「变更检测」任务一致地触发快照比对与订阅通知。

        Args:
            auto_detect_changes: 为 False 时仅同步模块列表（不拉文档、不发变更类通知）。

        Returns:
            Dict[str, Any]: 执行结果；``auto_detect_changes=True`` 时含 ``change_detection`` 统计。
        """
        await self.service_discovery.discover_and_sync()

        result: dict[str, Any] = {"service_discovery": "completed"}

        if auto_detect_changes:
            change_result = await self.run_change_detection()
            result["change_detection"] = change_result

        return result

    def _calculate_hash(self, content: str) -> str:
        """计算内容的 MD5 哈希值

        Args:
            content: 要计算哈希的内容

        Returns:
            str: MD5 哈希值
        """
        return hashlib.md5(content.encode("utf-8")).hexdigest()

    def _record_check_heartbeat(self, module_name: str) -> None:
        """在成功拉取文档并完成本轮检测分支后刷新 ``last_check_time``。"""
        self.db_repo.update_module_check_time(name=module_name, project_name=self.project_name)

    async def _fetch_swagger_json(self, module_name: str) -> dict[str, Any] | None:
        """获取模块文档 JSON。

        根据项目配置的文档来源策略拉取模块文档。

        Args:
            module_name: 模块名

        Returns:
            Optional[Dict[str, Any]]: 文档 JSON 对象，如果获取失败则返回 None
        """
        log_id: int | None = None
        if self.log_repo:
            try:
                log_id = self.log_repo.create_log(
                    category=LogCategory.HTTP_REQUEST,
                    name=f"fetch_swagger/{module_name}",
                    context={"project_name": self.project_name, "module_name": module_name},
                )
            except Exception:
                log_id = None

        try:
            strategies = self.registry.resolve(self.doc_source_type)
            source_config = DocSourceConfig(
                project_name=self.project_name,
                doc_source_type=self.doc_source_type,
                base_url=self.base_url,
                openapi_url=self.openapi_url,
                default_module_name=self.default_module_name,
            )
            payload = await strategies.source.fetch_module_document(source_config, module_name)
            if self.log_repo and log_id is not None:
                try:
                    self.log_repo.finish_log(log_id, LogStatus.SUCCESS, summary="文档拉取成功")
                except Exception:
                    pass
            return payload
        except (httpx.HTTPError, httpx.RequestError, KeyError, ValueError, RuntimeError) as e:
            if self.log_repo and log_id is not None:
                try:
                    self.log_repo.finish_log(log_id, LogStatus.FAILED, error_message=str(e))
                except Exception:
                    pass
            # 获取失败，记录日志但不抛出异常（允许其他模块继续检测）
            print(f"[MonitorService] 获取模块 {module_name} 的 Swagger JSON 失败: {e}")
            return None

    async def check_module_changes(self, module_name: str) -> bool:
        """检查模块的变更

        Args:
            module_name: 模块名

        Returns:
            bool: 规范化 JSON 相对库中快照有变化并完成写库/通知流程时返回 True；哈希相同或拉取失败为 False。
                成功拉取文档时无论是否变更，都会刷新 ``last_check_time``；拉取失败则不刷新。
        """
        # 1. 获取当前 Swagger JSON
        current_json = await self._fetch_swagger_json(module_name)
        if current_json is None:
            # 如果获取失败，跳过
            return False

        # 2. 计算当前内容的哈希
        current_content = json.dumps(current_json, ensure_ascii=False, sort_keys=True)
        current_hash = self._calculate_hash(current_content)

        # 3–7. 在 BEGIN IMMEDIATE 事务内读哈希/快照并写回，避免并发双读「无快照」重复触发首次基线
        baseline_report: ChangeReport | None = None
        change_report: ChangeReport | None = None
        outcome = "unchanged"

        with self.db_repo.immediate_transaction() as conn:
            old_hash = self.db_repo.get_snapshot_hash_tx(conn, module_name, self.project_name)
            if old_hash == current_hash:
                outcome = "unchanged"
            else:
                old_json = self.db_repo.get_snapshot_tx(conn, module_name, self.project_name)
                if old_json is None:
                    self.db_repo.save_snapshot_tx(
                        conn, module_name, current_content, current_hash, self.project_name
                    )
                    baseline_report = ChangeReport()
                    baseline_report.other_changes.append(
                        "首次建立 OpenAPI 文档快照（此前无库中基线）。请使用 MCP docs 资源核对全量接口。"
                    )
                    baseline_report.__post_init__()
                    diff_text = self.change_detector.format_to_text(baseline_report)
                    self.db_repo.save_change_log_tx(
                        conn,
                        module_name,
                        diff_text,
                        self.project_name,
                        source="auto_detection",
                        change_report_json=json.dumps(baseline_report.to_dict(), ensure_ascii=False),
                    )
                    outcome = "baseline"
                else:
                    change_report = self.change_detector.detect(old_json, current_json)
                    if not change_report.has_changes():
                        _op = (old_hash or "")[:12]
                        _np = (current_hash or "")[:12]
                        change_report.other_changes.append(
                            f"OpenAPI 规范化 JSON 与库中快照不一致（MD5 {_op}… → {_np}…），"
                            "结构化 Diff 未列出路径级增删改；请用 MCP docs 资源核对全量接口。"
                        )
                        change_report.__post_init__()
                    diff_text = self.change_detector.format_to_text(change_report)
                    self.db_repo.save_change_log_tx(
                        conn,
                        module_name,
                        diff_text,
                        self.project_name,
                        source="auto_detection",
                        change_report_json=json.dumps(change_report.to_dict(), ensure_ascii=False),
                    )
                    self.db_repo.save_snapshot_tx(
                        conn, module_name, current_content, current_hash, self.project_name
                    )
                    outcome = "diff"

        if outcome == "unchanged":
            self._record_check_heartbeat(module_name)
            return False

        if outcome == "baseline":
            assert baseline_report is not None
            subscribers = self.db_repo.get_subscribers(module_name, project_name=self.project_name)
            if subscribers:
                await self.notification_service.notify_subscribers(
                    module_name,
                    baseline_report,
                    subscribers,
                    project_name=self.project_name,
                )
            self._record_check_heartbeat(module_name)
            return True

        assert change_report is not None
        subscribers = self.db_repo.get_subscribers(module_name, project_name=self.project_name)
        if subscribers:
            await self.notification_service.notify_subscribers(
                module_name,
                change_report,
                subscribers,
                project_name=self.project_name,
            )
        self._record_check_heartbeat(module_name)
        return True

    @log_task(
        category=LogCategory.SCHEDULED_TASK,
        name="change_detection",
        context_fn=lambda self, *_args, **_kwargs: {"project_name": self.project_name},
    )
    async def run_change_detection(self) -> dict[str, int]:
        """执行变更检测

        遍历所有活跃模块，检测变更并发送通知。
        这里不要求模块已发布（manual_control=1），只要模块处于活跃状态即可检测。

        Returns:
            Dict[str, int]: 检测结果统计，包含 checked_modules 和 changed_modules
        """
        # 获取项目下全部模块后，仅按 is_active 过滤。
        # get_modules(include_inactive=False) 会附带 manual_control=1 条件，
        # 这会导致未发布模块无法参与变更检测。
        all_modules = self.db_repo.get_modules(
            include_inactive=True, project_name=self.project_name
        )
        modules = [module for module in all_modules if module.is_active]

        checked_modules = 0
        changed_modules = 0

        for module in modules:
            checked_modules += 1
            if await self.check_module_changes(module.name):
                changed_modules += 1

        return {"checked_modules": checked_modules, "changed_modules": changed_modules}

    async def run_full_check(self) -> dict[str, Any]:
        """执行完整的检查流程

        包括服务发现和变更检测。

        Returns:
            Dict[str, Any]: 检查结果统计
        """
        # 1. 执行服务发现（自动执行变更检测）
        result = await self.run_service_discovery(auto_detect_changes=True)

        return result
