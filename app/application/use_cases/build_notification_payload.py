"""构建统一通知负载用例。"""

from __future__ import annotations

import json
from typing import Any

from app.domain.models import NotificationHighlight, NotificationPayload, NotificationStats


class BuildNotificationPayloadUseCase:
    """从结构化变更日志构建通知负载。"""

    def execute(
        self,
        *,
        project_name: str,
        module_name: str,
        change_log_id: int,
        source: str,
        created_at: str,
        change_report_json: str,
        detail_url: str = "",
        max_highlights: int = 20,
    ) -> NotificationPayload:
        """构建通知负载。

        Args:
            project_name: 项目名。
            module_name: 模块名。
            change_log_id: 变更日志 ID。
            source: 日志来源。
            created_at: 创建时间字符串。
            change_report_json: 结构化变更 JSON 文本。
            detail_url: 管理页详情链接。
            max_highlights: 最大高亮条目数。

        Returns:
            NotificationPayload: 统一通知负载模型。
        """
        data = self._safe_load(change_report_json)
        stats = self._extract_stats(data)
        highlights = self._extract_highlights(data)[:max_highlights]
        detail_quality = str(data.get("detail_quality", "") or "").strip()
        if not detail_quality:
            detail_quality = "complete" if highlights or stats.total == 0 else "missing"

        return NotificationPayload(
            project_name=project_name,
            module_name=module_name,
            change_log_id=change_log_id,
            source=source,
            created_at=created_at,
            stats=stats,
            highlights=highlights,
            priority_hint=self._build_priority_hint(stats),
            detail_url=detail_url,
            detail_quality=detail_quality,
        )

    @staticmethod
    def _safe_load(change_report_json: str) -> dict[str, Any]:
        try:
            loaded = json.loads(change_report_json) if change_report_json else {}
            return loaded if isinstance(loaded, dict) else {}
        except (TypeError, ValueError):
            return {}

    @staticmethod
    def _extract_stats(data: dict[str, Any]) -> NotificationStats:
        summary = data.get("summary", {})
        if isinstance(summary, dict):
            return NotificationStats(
                added=int(summary.get("added_apis", 0) or 0),
                removed=int(summary.get("removed_apis", 0) or 0),
                modified=int(summary.get("modified_apis", 0) or 0),
                other=int(summary.get("other_changes", 0) or 0),
                total=int(summary.get("total_changes", 0) or 0),
            )
        stats = data.get("stats", {})
        if isinstance(stats, dict):
            return NotificationStats(
                added=int(stats.get("added", 0) or 0),
                removed=int(stats.get("removed", 0) or 0),
                modified=int(stats.get("modified", 0) or 0),
                other=int(stats.get("other", 0) or 0),
                total=int(stats.get("total", 0) or 0),
            )
        return NotificationStats()

    def _extract_highlights(self, data: dict[str, Any]) -> list[NotificationHighlight]:
        highlights: list[NotificationHighlight] = []

        added_methods = data.get("added_api_methods", {})
        if not isinstance(added_methods, dict):
            added_methods = {}

        added_ops = data.get("added_api_operations", [])
        if isinstance(added_ops, list) and added_ops:
            for op in added_ops:
                if not isinstance(op, dict):
                    continue
                path = str(op.get("path", "") or "").strip()
                if not path:
                    continue
                method = str(op.get("method", "") or "").strip().upper()
                highlights.append(
                    NotificationHighlight(change_type="added", method=method, path=path, summary="新增接口")
                )
        else:
            for path in data.get("added_apis", []) if isinstance(data.get("added_apis", []), list) else []:
                clean_path = str(path or "").strip()
                if not clean_path:
                    continue
                method = str(added_methods.get(clean_path, "") or "").strip().upper()
                highlights.append(
                    NotificationHighlight(
                        change_type="added", method=method, path=clean_path, summary="新增接口"
                    )
                )

        removed_ops = data.get("removed_api_operations", [])
        if isinstance(removed_ops, list) and removed_ops:
            for op in removed_ops:
                if not isinstance(op, dict):
                    continue
                path = str(op.get("path", "") or "").strip()
                if not path:
                    continue
                method = str(op.get("method", "") or "").strip().upper()
                highlights.append(
                    NotificationHighlight(change_type="removed", method=method, path=path, summary="删除接口")
                )
        else:
            for path in data.get("removed_apis", []) if isinstance(data.get("removed_apis", []), list) else []:
                clean_path = str(path or "").strip()
                if not clean_path:
                    continue
                highlights.append(
                    NotificationHighlight(change_type="removed", method="", path=clean_path, summary="删除接口")
                )

        modified_seen: set[tuple[str, str]] = set()
        modified_apis = data.get("modified_apis", [])
        if isinstance(modified_apis, list):
            for item in modified_apis:
                if not isinstance(item, dict):
                    continue
                path = str(item.get("path", "") or "").strip()
                if not path:
                    continue
                method = str(item.get("method", "") or "").strip().upper()
                key = (path, method)
                if key in modified_seen:
                    continue
                modified_seen.add(key)
                old_value = str(item.get("old_value", "") or "").strip()
                new_value = str(item.get("new_value", "") or "").strip()
                if old_value or new_value:
                    summary = f"{old_value or '空'} -> {new_value or '空'}"
                else:
                    summary = "接口定义发生修改"
                highlights.append(
                    NotificationHighlight(change_type="modified", method=method, path=path, summary=summary)
                )

        other_changes = data.get("other_changes", [])
        if isinstance(other_changes, list):
            for other in other_changes:
                text = str(other or "").strip()
                if not text:
                    continue
                highlights.append(
                    NotificationHighlight(change_type="other", method="", path="", summary=text)
                )

        return highlights

    @staticmethod
    def _build_priority_hint(stats: NotificationStats) -> str:
        if stats.modified > 0:
            return f"建议优先处理: 修改接口 {stats.modified} 条"
        if stats.added > 0:
            return f"建议关注: 新增接口 {stats.added} 条"
        if stats.removed > 0:
            return f"建议排查: 删除接口 {stats.removed} 条"
        return "建议查看完整变更详情"
