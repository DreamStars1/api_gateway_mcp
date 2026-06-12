"""手动选择两条快照生成变更日志并落库。"""

from __future__ import annotations

import json
from typing import Any

from app.infrastructure.adapters.change_detector import ChangeDetector
from app.infrastructure.adapters.database_repo import DatabaseRepository


class CompareSnapshotsUseCase:
    """对同一项目-模块下两条历史快照做 OpenAPI diff，并写入 ``change_logs``。"""

    def __init__(self, db_repo: DatabaseRepository) -> None:
        """初始化用例。

        Args:
            db_repo: 数据库仓储（快照与变更日志）。
        """
        self._db = db_repo
        self._detector = ChangeDetector()

    def execute(
        self,
        *,
        project_name: str,
        module_name: str,
        from_snapshot_id: int,
        to_snapshot_id: int,
    ) -> dict[str, Any]:
        """比较 ``from_snapshot_id``（旧）与 ``to_snapshot_id``（新），保存结构化变更日志。

        Args:
            project_name: 项目名。
            module_name: 模块名。
            from_snapshot_id: 基准快照 ID（旧版文档）。
            to_snapshot_id: 对比快照 ID（新版文档）。

        Returns:
            dict[str, Any]: 含 ``ok`` (bool)、``message`` (str)、``change_log_id`` (int | None)。
        """
        if from_snapshot_id == to_snapshot_id:
            return {
                "ok": False,
                "message": "请选择两条不同的快照。",
                "change_log_id": None,
            }

        row_old = self._db.get_snapshot_history_by_id(
            from_snapshot_id, module_name, project_name
        )
        row_new = self._db.get_snapshot_history_by_id(
            to_snapshot_id, module_name, project_name
        )
        if not row_old or not row_new:
            return {
                "ok": False,
                "message": "未找到快照记录，或快照不属于当前项目/模块。",
                "change_log_id": None,
            }

        try:
            old_json = json.loads(row_old["content_json"])
            new_json = json.loads(row_new["content_json"])
            if not isinstance(old_json, dict) or not isinstance(new_json, dict):
                raise TypeError("snapshot content must be JSON objects")
        except (TypeError, ValueError) as exc:
            return {
                "ok": False,
                "message": f"快照 JSON 解析失败: {exc}",
                "change_log_id": None,
            }

        report = self._detector.detect(old_json, new_json)
        if not report.has_changes():
            return {
                "ok": True,
                "message": "两段快照对比无差异，未写入变更日志。",
                "change_log_id": None,
            }

        diff_text = self._detector.format_to_text(report)
        change_report_json = json.dumps(report.to_dict(), ensure_ascii=False)

        log_id = self._db.save_change_log(
            module_name,
            diff_text,
            project_name,
            source="manual_snapshot_compare",
            compare_from_snapshot_id=from_snapshot_id,
            compare_to_snapshot_id=to_snapshot_id,
            change_report_json=change_report_json,
        )

        return {
            "ok": True,
            "message": f"已生成变更日志 #{log_id}（来源：手动快照对比）。",
            "change_log_id": log_id,
        }
