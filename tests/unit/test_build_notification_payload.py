"""BuildNotificationPayloadUseCase 单元测试。"""

from __future__ import annotations

import json

from app.application.use_cases.build_notification_payload import BuildNotificationPayloadUseCase


def test_build_payload_with_change_report_summary_and_highlights():
    data = {
        "summary": {
            "added_apis": 1,
            "removed_apis": 0,
            "modified_apis": 2,
            "other_changes": 0,
            "total_changes": 3,
        },
        "added_api_operations": [{"path": "/api/users", "method": "POST"}],
        "modified_apis": [
            {
                "path": "/api/users/{id}",
                "method": "GET",
                "old_value": "required=False",
                "new_value": "required=True",
            }
        ],
    }
    uc = BuildNotificationPayloadUseCase()
    payload = uc.execute(
        project_name="mdt-screening",
        module_name="default",
        change_log_id=101,
        source="auto_detection",
        created_at="2026-04-17 10:00:00",
        change_report_json=json.dumps(data, ensure_ascii=False),
    )

    assert payload.project_name == "mdt-screening"
    assert payload.module_name == "default"
    assert payload.stats.model_dump()["total"] == 3
    assert payload.priority_hint == "建议优先处理: 修改接口 2 条"
    assert any(h.change_type == "added" and h.method == "POST" and h.path == "/api/users" for h in payload.highlights)
    assert any(h.change_type == "modified" and h.method == "GET" for h in payload.highlights)


def test_build_payload_with_invalid_json_falls_back_to_missing():
    uc = BuildNotificationPayloadUseCase()
    payload = uc.execute(
        project_name="p",
        module_name="m",
        change_log_id=1,
        source="auto_detection",
        created_at="",
        change_report_json="{invalid",
    )

    assert payload.stats.model_dump()["total"] == 0
    assert payload.highlights == []
    assert payload.detail_quality == "complete"
    assert payload.priority_hint == "建议查看完整变更详情"
