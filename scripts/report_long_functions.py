"""列出函数体行数超过阈值的定义（AST），供可维护性巡检；非门禁默认项。

用法:
  python scripts/report_long_functions.py [--threshold 80] [--root app]
"""

from __future__ import annotations

import argparse
import ast
from pathlib import Path


def _func_body_lines(node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    if not node.body:
        return 0
    start = node.body[0].lineno
    end = max(getattr(b, "end_lineno", b.lineno) for b in node.body)
    return end - start + 1


def _scan_file(path: Path, threshold: int) -> list[tuple[str, int]]:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))
    out: list[tuple[str, int]] = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            nlines = _func_body_lines(node)
            if nlines >= threshold:
                qn = f"{node.name}"
                out.append((qn, nlines))
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--threshold", type=int, default=80)
    parser.add_argument("--root", type=str, default="app")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1] / args.root
    if not root.is_dir():
        raise SystemExit(f"not a directory: {root}")

    reports: list[tuple[str, str, int]] = []
    for py in sorted(root.rglob("*.py")):
        if "venv" in py.parts or "__pycache__" in py.parts:
            continue
        for name, nlines in _scan_file(py, args.threshold):
            rel = py.relative_to(root.parent)
            reports.append((str(rel), name, nlines))

    if not reports:
        print(f"No functions >= {args.threshold} lines under {root}")
        return

    print(f"Functions with body >= {args.threshold} lines:\n")
    for rel, name, nlines in sorted(reports, key=lambda x: -x[2]):
        print(f"  {nlines:4d}  {rel} :: {name}")


if __name__ == "__main__":
    main()
