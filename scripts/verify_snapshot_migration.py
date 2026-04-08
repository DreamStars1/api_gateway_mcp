"""对指定 DB 触发 DatabaseRepository 初始化（含迁移）并打印 api_snapshots 约束与统计。"""

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.infrastructure.adapters.database_repo import DatabaseRepository  # noqa: E402


def main() -> None:
    db_path = ROOT / "data" / "api_gateway.db"
    if not db_path.exists():
        print(f"DB not found: {db_path}")
        sys.exit(1)

    print("Running DatabaseRepository init (migration)...")
    DatabaseRepository(db_path=str(db_path))

    conn = sqlite3.connect(str(db_path))
    try:
        ddl = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='api_snapshots'"
        ).fetchone()[0]
        print("\n=== api_snapshots DDL (prefix) ===")
        print(ddl[:400] + ("..." if len(ddl) > 400 else ""))
        assert "unique(project_name, module_name)" in ddl.lower(), "composite unique missing"

        cols = []
        for row in conn.execute("PRAGMA index_list('api_snapshots')"):
            if row[2]:
                idx = row[1]
                cols = [r[2] for r in conn.execute(f"PRAGMA index_info('{idx}')")]
                break
        print("\n=== unique index columns ===", cols)
        assert set(cols) == {"project_name", "module_name"}, cols

        n_default_mods = conn.execute(
            "SELECT COUNT(*) FROM api_modules WHERE name = 'default'"
        ).fetchone()[0]
        n_default_snaps = conn.execute(
            "SELECT COUNT(*) FROM api_snapshots WHERE module_name = 'default'"
        ).fetchone()[0]
        print("\n=== default rows: api_modules vs api_snapshots ===")
        print(f"  api_modules (name=default): {n_default_mods}")
        print(f"  api_snapshots (module_name=default): {n_default_snaps}")

        orphan = conn.execute(
            """
            SELECT COUNT(*) FROM change_logs c
            LEFT JOIN api_snapshots s
              ON s.project_name = c.project_name AND s.module_name = c.module_name
            WHERE c.diff_content LIKE '%首次建立 OpenAPI 文档快照%'
              AND s.module_name IS NULL
            """
        ).fetchone()[0]
        print(f"\n=== orphan baseline log rows (still no matching snapshot): {orphan}")
        print("(Expected >0 until each project re-runs change detection to refill snapshots.)")
    finally:
        conn.close()
    print("\nOK: migration + constraint checks passed.")


if __name__ == "__main__":
    main()
