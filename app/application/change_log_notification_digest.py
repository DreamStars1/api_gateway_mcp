"""从变更 diff 文本解析接口路径并生成订阅通知用的摘要与 Prompt 段落（无 Streamlit / 无 I/O）。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DiffPathDigest:
    """从 ``diff_content`` 解析出的新增/修改接口路径及展示行。"""

    added_paths: frozenset[str]
    modified_paths: frozenset[str]
    added_methods: dict[str, str]
    modified_methods: dict[str, str]
    modified_summaries: dict[str, str]
    api_list_lines: tuple[str, ...]
    added_count: int
    modified_count: int

def _parse_diff_api_line(line: str, prefix: str) -> tuple[str, str] | None:
    """解析单条 ``+`` 或 ``~`` 接口变更行，返回 ``(path, method)``。

    兼容两种格式：
    - ``format_to_text`` 输出：``  + GET /api/xxx`` / ``  ~ GET /api/xxx``（有缩进和 HTTP 方法）
    - 旧格式：``+ /api/xxx`` / ``~ /api/xxx``（无缩进，无 HTTP 方法）
    """
    # 去掉前缀（含前缀前的空格），再 strip
    payload = line.strip()
    if not payload.startswith(prefix.strip()):
        return None
    payload = payload[len(prefix.strip()):].strip()
    if not payload:
        return None

    parts = payload.split()
    if not parts:
        return None

    method = ""
    api_path = ""
    if parts[0].startswith("/"):
        # 格式：/path
        api_path = parts[0]
    elif len(parts) >= 2 and parts[1].startswith("/"):
        # 格式：METHOD /path
        method = parts[0].upper()
        api_path = parts[1]

    if not api_path.startswith("/"):
        return None

    return api_path, method


def _format_change_line(icon: str, action: str, api_path: str, method: str) -> str:
    """格式化带可选 HTTP 方法的变更展示行。"""
    method_prefix = f"{method} " if method else ""
    return f"  {icon} {action}: {method_prefix}{api_path}"


def parse_diff_path_digest(diff_content: str) -> DiffPathDigest:
    """解析 diff 文本中的接口变更行（去重）。

    兼容 ``format_to_text`` 输出格式：
    - ``  + METHOD /path`` 新增接口
    - ``  - METHOD /path`` 删除接口（计入 modified_count，展示为删除）
    - ``  ~ METHOD /path`` 修改接口

    Args:
        diff_content: 变更日志文本。

    Returns:
        DiffPathDigest: 提取后的路径摘要结果。
    """
    added_apis: set[str] = set()
    removed_apis: set[str] = set()
    modified_apis: set[str] = set()
    added_ops: set[tuple[str, str]] = set()
    removed_ops: set[tuple[str, str]] = set()
    modified_ops: set[tuple[str, str]] = set()
    added_methods: dict[str, str] = {}
    modified_methods: dict[str, str] = {}
    modified_summaries: dict[str, str] = {}
    changed_items: list[tuple[str, str, str]] = []
    pending_old_value: dict[str, str] = {}
    added_count = 0
    removed_count = 0
    modified_count = 0
    current_modified_path = ""
    for raw in diff_content.split("\n"):
        line = raw.strip()
        if line.startswith("+ "):
            parsed = _parse_diff_api_line(line, "+ ")
            if not parsed:
                continue
            api_path, method = parsed
            op_key = (api_path, method)
            if op_key not in added_ops:
                added_ops.add(op_key)
                added_apis.add(api_path)
                if method and api_path not in added_methods:
                    added_methods[api_path] = method
                changed_items.append(("added", api_path, method))
                added_count += 1
            current_modified_path = ""
        elif line.startswith("- "):
            parsed = _parse_diff_api_line(line, "- ")
            if not parsed:
                continue
            api_path, method = parsed
            op_key = (api_path, method)
            if op_key not in removed_ops:
                removed_ops.add(op_key)
                removed_apis.add(api_path)
                changed_items.append(("removed", api_path, method))
                removed_count += 1
            current_modified_path = ""
        elif line.startswith("~ "):
            parsed = _parse_diff_api_line(line, "~ ")
            if not parsed:
                continue
            api_path, method = parsed
            current_modified_path = api_path
            op_key = (api_path, method)
            if op_key not in modified_ops:
                modified_ops.add(op_key)
                modified_apis.add(api_path)
                if method and api_path not in modified_methods:
                    modified_methods[api_path] = method
                changed_items.append(("modified", api_path, method))
                modified_count += 1
        elif current_modified_path and line.startswith("旧值:"):
            pending_old_value[current_modified_path] = line.removeprefix("旧值:").strip()
        elif current_modified_path and line.startswith("新值:"):
            old_value = pending_old_value.get(current_modified_path, "").strip() or "空"
            new_value = line.removeprefix("新值:").strip() or "空"
            modified_summaries[current_modified_path] = f"{old_value} → {new_value}"
        elif current_modified_path and line.startswith("变更详情:"):
            modified_summaries[current_modified_path] = line.removeprefix("变更详情:").strip()
        else:
            current_modified_path = ""

    for path in modified_apis:
        if not modified_summaries.get(path):
            modified_summaries[path] = "（历史变更日志未包含具体 diff）"

    changed_lines: list[str] = []
    for kind, api_path, method in changed_items:
        if kind == "added":
            changed_lines.append(_format_change_line("✅", "新增", api_path, method))
        elif kind == "removed":
            changed_lines.append(_format_change_line("❌", "删除", api_path, method))
        else:
            changed_lines.append(_format_change_line("🔄", "修改", api_path, method))
            summary = modified_summaries.get(api_path, "（历史变更日志未包含具体 diff）")
            changed_lines.append(f"    变更详情: {summary}")

    return DiffPathDigest(
        added_paths=frozenset(added_apis),
        modified_paths=frozenset(modified_apis),
        added_methods=added_methods,
        modified_methods=modified_methods,
        modified_summaries=modified_summaries,
        api_list_lines=tuple(changed_lines),
        added_count=added_count,
        modified_count=modified_count + removed_count,
    )


def total_changes_estimate(digest: DiffPathDigest, diff_lines: list[str]) -> int:
    """返回变更总数。

    优先使用结构化解析结果；若为零则尝试从 diff 文本的「变更总数:」行读取；
    两者都没有时返回 0。

    Args:
        digest: 已解析的路径摘要。
        diff_lines: 变更日志文本按行拆分后的列表。

    Returns:
        int: 估算得到的变更总数。
    """
    direct = digest.added_count + digest.modified_count
    if direct > 0:
        return direct
    for line in diff_lines:
        stripped = line.strip()
        if stripped.startswith("变更总数:"):
            try:
                fallback_total = int(stripped.split(":", 1)[1].strip())
                return fallback_total
            except (ValueError, IndexError):
                pass
    # 兼容历史纯文本日志：无结构化路径、无“变更总数:”时，退化为按非空正文行估算。
    body_lines = [line.strip() for line in diff_lines if line.strip()]
    if not body_lines:
        return 0
    if body_lines[0].startswith("==="):
        return max(len(body_lines) - 1, 0)
    return len(body_lines)


def build_mcp_cursor_prompt_sections(
    digest: DiffPathDigest,
    module_name: str,
    project_name: str,
) -> str:
    """生成邮件/飞书共用的「Cursor + MCP」操作说明段落。

    Args:
        digest: 已解析的路径摘要。
        module_name: 模块名。
        project_name: 项目名。

    Returns:
        str: 可直接拼接到通知正文的 Prompt 文本。
    """
    sections: list[str] = []

    if digest.added_paths:
        sections.append("【新增接口 - 生成 API 和 JSDoc】")
        sections.append(
            "对于以下新增接口，请使用 MCP 工具查询接口详情，并生成对应的 API 函数和 JSDoc 注释："
        )
        for api_path in sorted(digest.added_paths):
            sections.append(f"  - {api_path}")
        sections.append("")
        sections.append("操作步骤：")
        sections.append("1. 使用 MCP 工具查询接口详情：")
        sections.append(
            f"   - 先调用 mcp://gateway/projects/{project_name}/docs/{module_name} 获取接口列表"
        )
        sections.append("   - 找到对应的接口，获取其 HTTP 方法（GET/POST/PUT/DELETE 等）")
        sections.append(
            f"   - 调用 mcp://gateway/projects/{project_name}/api/{module_name}/{{path}}/{{method}} 获取完整的接口定义"
        )
        sections.append("2. 根据接口定义生成：")
        sections.append("   - TypeScript/JavaScript API 函数（包含请求参数类型、返回值类型）")
        sections.append("   - 完整的 JSDoc 注释（包含 @param、@returns、@example 等）")
        sections.append("   - 错误处理逻辑")
        sections.append("")

    if digest.modified_paths:
        sections.append("【修改接口 - 更新对应逻辑】")
        sections.append("对于以下修改接口，请使用 MCP 工具查询最新接口定义，并更新相关代码：")
        for api_path in sorted(digest.modified_paths):
            sections.append(f"  - {api_path}")
        sections.append("")
        sections.append("操作步骤：")
        sections.append("1. 使用 MCP 工具查询最新接口定义：")
        sections.append(
            f"   - 调用 mcp://gateway/projects/{project_name}/api/{module_name}/{{path}}/{{method}} 获取最新的接口定义"
        )
        sections.append("2. 对比旧代码和新定义，更新以下内容：")
        sections.append("   - 更新请求参数类型和验证逻辑")
        sections.append("   - 更新返回值类型和处理逻辑")
        sections.append("   - 更新 JSDoc 注释")
        sections.append("   - 检查并更新相关的业务逻辑代码")
        sections.append("")

    return "\n".join(sections).rstrip()


def format_api_list_text(digest: DiffPathDigest, total_changes: int) -> str:
    """将接口变更摘要格式化为通知中的列表文本。

    Args:
        digest: 已解析的路径摘要。
        total_changes: 变更总数估算值。

    Returns:
        str: 适用于通知正文的多行文本。
    """
    if not digest.api_list_lines:
        if total_changes > 0:
            return (
                "  （本次变更日志仅包含汇总计数，未提供接口级明细；"
                "请使用 MCP 资源或管理界面查看完整变更详情）"
            )
        return "  （无接口变更）"
    return "\n".join(digest.api_list_lines)


def build_manual_email_subject_body(
    digest: DiffPathDigest,
    module_name: str,
    project_name: str,
    diff_lines: list[str],
) -> tuple[str, str]:
    """构建手动发送场景下的邮件主题与正文。

    Args:
        digest: 已解析的路径摘要。
        module_name: 模块名。
        project_name: 项目名。
        diff_lines: 变更日志文本按行拆分后的列表。

    Returns:
        tuple[str, str]: ``(subject, body)``。
    """
    total_changes = total_changes_estimate(digest, diff_lines)
    api_list_text = format_api_list_text(digest, total_changes)
    prompt_text = build_mcp_cursor_prompt_sections(digest, module_name, project_name)

    subject = f"【API 变更通知】模块 {module_name} 发生 {total_changes} 处接口变动"
    body = f"""
您好，

检测到模块 {module_name} 的 API 接口发生变更。

📊 变更统计：
  - 新增接口: {digest.added_count} 个
  - 修改接口: {digest.modified_count} 个
  - 变更总数: {total_changes} 处

📋 变更的接口列表：
{api_list_text}

💡 使用 Cursor 自动修复：
  1. 在 Cursor 中打开相关代码文件
  2. 使用 MCP 工具获取变更详情：mcp://gateway/projects/{project_name}/changes/{module_name}
  3. 根据变更信息自动修改代码

{prompt_text}

📝 查看完整变更详情：
  请访问管理界面查看完整的变更日志和详细信息。

此致
API Gateway MCP Server
    """.strip()
    return subject, body


def build_manual_feishu_text(
    digest: DiffPathDigest,
    module_name: str,
    project_name: str,
    created_at: str,
    diff_lines: list[str],
) -> str:
    """构建手动发送场景下的飞书纯文本正文。

    Args:
        digest: 已解析的路径摘要。
        module_name: 模块名。
        project_name: 项目名。
        created_at: 展示用时间字符串。
        diff_lines: 变更日志文本按行拆分后的列表。

    Returns:
        str: 飞书 webhook 文本内容。
    """
    total_changes = total_changes_estimate(digest, diff_lines)
    api_list_text = format_api_list_text(digest, total_changes)
    prompt_text = build_mcp_cursor_prompt_sections(digest, module_name, project_name)

    summary_text = "\n".join(
        [
            f"模块: {module_name}",
            f"变更时间: {created_at}",
            "📊 变更统计：",
            f"  - 新增接口: {digest.added_count} 个",
            f"  - 修改接口: {digest.modified_count} 个",
            f"  - 变更总数: {total_changes} 处",
        ]
    )

    full_text = (
        f"【API 变更通知】\n\n{summary_text}\n\n📋 变更的接口列表：\n{api_list_text}\n\n"
        "💡 使用 Cursor 自动修复：\n"
        "  1. 在 Cursor 中打开相关代码文件\n"
        f"  2. 使用 MCP 工具获取变更详情：mcp://gateway/projects/{project_name}/changes/{module_name}\n"
        "  3. 根据变更信息自动修改代码"
    )
    if prompt_text:
        full_text += f"\n\n{prompt_text}"
    full_text += "\n\n📝 查看完整变更详情：\n  请访问管理界面查看完整的变更日志和详细信息。"

    return full_text
