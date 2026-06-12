"""生成逐模块文档字符串待办清单。

扫描 ``app/`` 下的 Python 模块，检查公共类/函数/方法是否缺少
Google Style 文档字符串关键段落（Args/Returns）。
"""

from __future__ import annotations

import argparse
import ast
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
TARGET_DIR = ROOT_DIR / "app"
OUTPUT_FILE = ROOT_DIR / "documents" / "TODO_DOCSTRING_BY_MODULE.md"


@dataclass
class Issue:
    """单个待办问题。"""

    symbol: str
    kind: str
    details: str


def _is_public_function(name: str) -> bool:
    """判断是否公共函数。"""
    return not name.startswith("_")


def _is_public_method(name: str) -> bool:
    """判断是否公共方法。"""
    return name == "__init__" or not name.startswith("_")


def _has_section(doc: str, section: str) -> bool:
    """检查文档字符串是否包含指定段落标题。"""
    return f"{section}:" in doc


def _function_has_non_self_args(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """判断函数是否有实际业务参数（排除 self/cls）。"""
    args = list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs)
    arg_names = [arg.arg for arg in args]
    return any(name not in {"self", "cls"} for name in arg_names)


def _returns_value(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """根据返回注解粗略判断是否应有 Returns 段落。"""
    ann = node.returns
    if ann is None:
        return False
    if isinstance(ann, ast.Constant) and ann.value is None:
        return False
    if isinstance(ann, ast.Name) and ann.id == "None":
        return False
    return True


def _check_function_doc(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    symbol: str,
) -> list[Issue]:
    """检查函数/方法文档字符串。"""
    issues: list[Issue] = []
    doc = ast.get_docstring(node)
    if not doc:
        issues.append(
            Issue(symbol=symbol, kind="缺少文档字符串", details="需要 Google Style docstring")
        )
        return issues

    if _function_has_non_self_args(node) and not _has_section(doc, "Args"):
        issues.append(
            Issue(symbol=symbol, kind="缺少 Args 段落", details="存在参数但 docstring 无 Args")
        )

    if _returns_value(node) and not _has_section(doc, "Returns"):
        issues.append(
            Issue(
                symbol=symbol, kind="缺少 Returns 段落", details="有返回值但 docstring 无 Returns"
            )
        )

    return issues


def _iter_python_files(root: Path) -> Iterable[Path]:
    """遍历目标目录中的 Python 文件。"""
    for file_path in sorted(root.rglob("*.py")):
        if file_path.name == "__init__.py":
            continue
        yield file_path


def _analyze_module(file_path: Path) -> list[Issue]:
    """分析单个模块中的文档字符串问题。"""
    source = file_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(file_path))
    issues: list[Issue] = []

    module_doc = ast.get_docstring(tree)
    if not module_doc:
        issues.append(
            Issue(symbol="<module>", kind="缺少模块文档字符串", details="文件开头需提供模块级说明")
        )

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not _is_public_function(node.name):
                continue
            issues.extend(_check_function_doc(node, f"{node.name}()"))
            continue

        if isinstance(node, ast.ClassDef):
            class_doc = ast.get_docstring(node)
            if not class_doc:
                issues.append(
                    Issue(
                        symbol=node.name,
                        kind="缺少类文档字符串",
                        details="公共类需提供 Google Style 类说明",
                    )
                )
            for child in node.body:
                if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                if not _is_public_method(child.name):
                    continue
                symbol = f"{node.name}.{child.name}()"
                issues.extend(_check_function_doc(child, symbol))

    return issues


def _safe_relative(path: Path, base: Path) -> str:
    """安全获取相对路径，失败时返回绝对路径字符串。"""
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return path.as_posix()


def _render_markdown(
    results: list[tuple[Path, list[Issue]]],
    scan_root: Path,
) -> str:
    """渲染 Markdown TODO 清单。"""
    total_issues = sum(len(issues) for _, issues in results)
    lines: list[str] = [
        "# 逐模块文档注释 TODO 清单",
        "",
        f"- 扫描范围: `{_safe_relative(scan_root, ROOT_DIR)}`",
        f"- 模块数: `{len(results)}`",
        f"- 待办总数: `{total_issues}`",
        "",
        "> 规则: 公共类/函数/方法需使用 Google Style docstring；有参数需 `Args`，有返回值需 `Returns`。",
        "",
    ]

    for file_path, issues in results:
        relative = _safe_relative(file_path, ROOT_DIR)
        lines.append(f"## `{relative}`")
        lines.append("")
        if not issues:
            lines.append("- [x] 无待办")
            lines.append("")
            continue

        for issue in issues:
            lines.append(f"- [ ] `{issue.symbol}` - {issue.kind}（{issue.details}）")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _parse_args() -> argparse.Namespace:
    """解析命令行参数。"""
    parser = argparse.ArgumentParser(description="生成逐模块文档字符串待办清单")
    parser.add_argument(
        "-i",
        "--input-dir",
        default=str(TARGET_DIR),
        help="要扫描的 Python 目录（默认: app）",
    )
    parser.add_argument(
        "-o",
        "--output-file",
        default=str(OUTPUT_FILE),
        help="输出 Markdown 文件路径（默认: documents/TODO_DOCSTRING_BY_MODULE.md）",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="若存在未完成的 `- [ ]` 待办则退出码为 1（供 check_dev 门禁使用）",
    )
    return parser.parse_args()


def main() -> None:
    """执行扫描并写出 TODO 文件。"""
    args = _parse_args()
    input_dir = Path(args.input_dir).resolve()
    output_file = Path(args.output_file).resolve()

    if not input_dir.exists() or not input_dir.is_dir():
        raise ValueError(f"输入目录不存在或不是目录: {input_dir}")

    results: list[tuple[Path, list[Issue]]] = []
    for py_file in _iter_python_files(input_dir):
        issues = _analyze_module(py_file)
        results.append((py_file, issues))

    content = _render_markdown(results, scan_root=input_dir)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(content, encoding="utf-8")
    print(f"已生成: {output_file}")

    if args.strict:
        open_todos = sum(1 for _, issues in results for _ in issues)
        if open_todos > 0:
            print(f"严格模式: 仍有 {open_todos} 条 docstring 待办，退出码 1。")
            raise SystemExit(1)


if __name__ == "__main__":
    main()
