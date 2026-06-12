"""change_log_notification_digest 单元测试。"""

from app.application.change_log_notification_digest import (
    build_manual_email_subject_body,
    build_manual_feishu_text,
    parse_diff_path_digest,
    total_changes_estimate,
)


def test_parse_diff_finds_added_and_modified():
    diff = """
=== x ===
+ /api/v1/foo
+ /api/v1/foo
~ /api/v1/bar
"""
    d = parse_diff_path_digest(diff)
    assert d.added_paths == frozenset({"/api/v1/foo"})
    assert d.modified_paths == frozenset({"/api/v1/bar"})
    assert d.added_count == 1
    assert d.modified_count == 1
    assert d.modified_summaries["/api/v1/bar"] == "（历史变更日志未包含具体 diff）"


def test_total_changes_estimate_fallback_line_count():
    diff = "=== no paths ===\nline1\nline2\n"
    lines = diff.split("\n")
    d = parse_diff_path_digest(diff)
    assert d.added_count == 0
    assert total_changes_estimate(d, lines) == 2


def test_email_subject_contains_module():
    diff = "+ /api/a\n"
    d = parse_diff_path_digest(diff)
    subj, body = build_manual_email_subject_body(d, "mod", "proj", diff.split("\n"))
    assert "mod" in subj
    assert "/api/a" in body


def test_parse_diff_keeps_http_method_and_render_text():
    diff = "+ POST /api/users\n~ PUT /api/users/{id}\n"
    d = parse_diff_path_digest(diff)
    assert d.added_methods["/api/users"] == "POST"
    assert d.modified_methods["/api/users/{id}"] == "PUT"

    _, body = build_manual_email_subject_body(d, "mod", "proj", diff.split("\n"))
    assert "✅ 新增: POST /api/users" in body
    assert "🔄 修改: PUT /api/users/{id}" in body
    assert "变更详情: （历史变更日志未包含具体 diff）" in body


def test_parse_diff_extracts_old_new_summary():
    diff = """
=== API 变更报告 ===
【修改接口】
  ~ PATCH /api/v1/schema/{document_type}
    旧值: required=True
    新值: required=False
""".strip()
    d = parse_diff_path_digest(diff)
    assert d.modified_methods["/api/v1/schema/{document_type}"] == "PATCH"
    assert d.modified_summaries["/api/v1/schema/{document_type}"] == "required=True → required=False"

    _, body = build_manual_email_subject_body(d, "default", "proj", diff.split("\n"))
    assert "🔄 修改: PATCH /api/v1/schema/{document_type}" in body
    assert "变更详情: required=True → required=False" in body


def test_parse_diff_keeps_same_path_multiple_methods():
    diff = "+ GET /api/multi\n+ POST /api/multi\n"
    d = parse_diff_path_digest(diff)
    assert d.added_count == 2
    assert "✅ 新增: GET /api/multi" in "\n".join(d.api_list_lines)
    assert "✅ 新增: POST /api/multi" in "\n".join(d.api_list_lines)


def test_manual_feishu_text_uses_summary_only_hint_when_total_nonzero_without_api_lines():
    diff = "=== API 变更报告 ===\n变更总数: 1\n"
    d = parse_diff_path_digest(diff)
    text = build_manual_feishu_text(d, "default", "mdt-screening", "2026-04-17 09:50:41", diff.split("\n"))
    assert "变更总数: 1 处" in text
    assert "未提供接口级明细" in text
    assert "（无接口变更）" not in text
