"""CompareSnapshotsUseCase 单元测试。"""

from unittest.mock import MagicMock

from app.application.use_cases.compare_snapshots import CompareSnapshotsUseCase


def test_execute_rejects_identical_snapshot_ids() -> None:
    """相同 from/to 时不访问数据库并返回失败。"""
    repo = MagicMock()
    uc = CompareSnapshotsUseCase(repo)
    out = uc.execute(
        project_name="proj",
        module_name="mod",
        from_snapshot_id=5,
        to_snapshot_id=5,
    )
    assert out["ok"] is False
    assert out["change_log_id"] is None
    repo.get_snapshot_history_by_id.assert_not_called()
