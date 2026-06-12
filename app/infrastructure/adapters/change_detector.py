"""变更检测器

负责对比两个 Swagger JSON，识别变更并生成结构化报告。
"""

from dataclasses import dataclass, field
from typing import Any

from deepdiff import DeepDiff

@dataclass
class ChangeReport:
    """变更报告数据结构

    Attributes:
        added_apis: 新增的接口路径列表（兼容字段）
        added_api_methods: 新增接口的 HTTP 方法映射（路径 -> 方法）
        added_api_operations: 新增接口操作列表（path + method）
        removed_apis: 删除的接口路径列表（兼容字段）
        removed_api_operations: 删除接口操作列表（path + method）
        modified_apis: 修改的接口列表，每个元素包含路径、旧值、新值
        added_parameters: 新增的参数路径列表
        removed_parameters: 删除的参数路径列表
        added_fields: 新增的字段路径列表（响应 schema）
        removed_fields: 删除的字段路径列表（响应 schema）
        other_changes: 其他类型的变更（无法分类的）
        summary: 统计信息，包含各类变更的数量
    """

    added_apis: list[str] = field(default_factory=list)
    added_api_methods: dict[str, str] = field(default_factory=dict)
    added_api_operations: list[dict[str, str]] = field(default_factory=list)
    removed_apis: list[str] = field(default_factory=list)
    removed_api_operations: list[dict[str, str]] = field(default_factory=list)
    modified_apis: list[dict[str, Any]] = field(default_factory=list)
    added_parameters: list[str] = field(default_factory=list)
    removed_parameters: list[str] = field(default_factory=list)
    added_fields: list[str] = field(default_factory=list)
    removed_fields: list[str] = field(default_factory=list)
    other_changes: list[str] = field(default_factory=list)
    summary: dict[str, int] = field(default_factory=dict)

    def __post_init__(self):
        """计算统计信息"""
        added_api_count = len(self.added_api_operations) if self.added_api_operations else len(self.added_apis)
        removed_api_count = (
            len(self.removed_api_operations) if self.removed_api_operations else len(self.removed_apis)
        )
        self.summary = {
            "added_apis": added_api_count,
            "removed_apis": removed_api_count,
            "modified_apis": len(self.modified_apis),
            "added_parameters": len(self.added_parameters),
            "removed_parameters": len(self.removed_parameters),
            "added_fields": len(self.added_fields),
            "removed_fields": len(self.removed_fields),
            "other_changes": len(self.other_changes),
            "total_changes": (
                added_api_count
                + removed_api_count
                + len(self.modified_apis)
                + len(self.added_parameters)
                + len(self.removed_parameters)
                + len(self.added_fields)
                + len(self.removed_fields)
                + len(self.other_changes)
            ),
        }

    def has_changes(self) -> bool:
        """判断是否有变更。

        Returns:
            bool: 当变更总数大于 0 时返回 ``True``，否则返回 ``False``。
        """
        return self.summary.get("total_changes", 0) > 0

    def to_dict(self) -> dict[str, Any]:
        """转换为字典格式（用于 JSON 序列化）。

        Returns:
            Dict[str, Any]: 可直接序列化为 JSON 的变更报告数据。
        """
        return {
            "added_apis": self.added_apis,
            "added_api_methods": self.added_api_methods,
            "added_api_operations": self.added_api_operations,
            "removed_apis": self.removed_apis,
            "removed_api_operations": self.removed_api_operations,
            "modified_apis": self.modified_apis,
            "added_parameters": self.added_parameters,
            "removed_parameters": self.removed_parameters,
            "added_fields": self.added_fields,
            "removed_fields": self.removed_fields,
            "other_changes": self.other_changes,
            "summary": self.summary,
        }


class ChangeDetector:
    """变更检测器

    负责对比两个 Swagger JSON，识别变更并生成结构化报告。
    """

    _HTTP_METHOD_KEYS = {
        "get",
        "post",
        "put",
        "delete",
        "patch",
        "head",
        "options",
        "trace",
    }

    @classmethod
    def _extract_http_method_from_path_item(cls, path_item: Any) -> str:
        """从 ``paths`` 下某个 path item 中提取首个有效 HTTP 方法。"""
        if not isinstance(path_item, dict):
            return ""
        for key in path_item:
            lower_key = str(key).lower()
            if lower_key in cls._HTTP_METHOD_KEYS:
                return lower_key.upper()
        return ""

    @classmethod
    def _extract_http_method_from_change_path(cls, change_path: str) -> str:
        """从 DeepDiff 的 ``change_path`` 中提取 HTTP 方法。"""
        if not change_path:
            return ""
        parts = change_path.split("'")
        for part in parts:
            lower_part = part.lower()
            if lower_part in cls._HTTP_METHOD_KEYS:
                return lower_part.upper()
        return ""

    @classmethod
    def _collect_path_methods_map(cls, payload: dict[str, Any]) -> dict[str, set[str]]:
        """收集 ``paths`` 下每个 path 的 HTTP 方法集合。"""
        path_map: dict[str, set[str]] = {}
        paths_obj = payload.get("paths", {})
        if not isinstance(paths_obj, dict):
            return path_map

        for api_path, path_item in paths_obj.items():
            if not isinstance(path_item, dict):
                continue
            methods = {
                str(k).upper()
                for k in path_item
                if str(k).lower() in cls._HTTP_METHOD_KEYS
            }
            if methods:
                path_map[str(api_path)] = methods
        return path_map

    @classmethod
    def _is_path_method_node(cls, diff_path: str) -> bool:
        """判断 DeepDiff 路径是否定位到 ``paths['/x']['method']`` 层级。"""
        parts = diff_path.split("'")
        if len(parts) < 6:
            return False
        return parts[1] == "paths" and parts[3].startswith("/") and parts[5].lower() in cls._HTTP_METHOD_KEYS

    @staticmethod
    def _extract_api_path_from_diff_path(diff_path: str) -> str:
        """从 DeepDiff 路径字符串中提取 Swagger ``paths`` 下的接口路径。

        例如 ``root['paths']['/api/user']['get']['parameters'][0]`` → ``/api/user``。
        路径不在 ``paths`` 下或无法解析时返回空字符串。
        """
        parts = diff_path.split("'")
        # parts[1] == 'paths', parts[3] == '/api/xxx'
        if len(parts) >= 4 and parts[1] == "paths" and parts[3].startswith("/"):
            return parts[3]
        return ""

    def _classify_and_record_diff_item(
        self,
        report: ChangeReport,
        diff_path: str,
        old_value: str,
        new_value: str,
        existing_api_paths: set[str],
    ) -> None:
        """将单条 DeepDiff 变更项分类并写入 report。

        分类规则（按优先级）：
        1. ``paths['/x']['method']`` 层级节点 → 接口新增/删除，已由路径集合对比处理，跳过
        2. 路径包含 ``parameters`` → 参数变更，同步标记接口为已修改
        3. 路径包含 ``properties`` 或 ``schema``（且不含 ``parameters``）→ 字段变更，同步标记接口为已修改
        4. 路径在 ``paths`` 下但不属于以上类型 → 接口内其他值变更，标记接口为已修改
        5. 其他 → 写入 ``other_changes``

        Args:
            report: 变更报告，原地修改。
            diff_path: DeepDiff 返回的路径字符串（``item.path()``）。
            old_value: 变更前的值（字符串化，空字符串表示新增）。
            new_value: 变更后的值（字符串化，空字符串表示删除）。
            existing_api_paths: 在「变更方向」上仍存在的接口路径集合。
                对于新增类变更传 ``old_api_paths``（接口在旧版中存在才算修改）；
                对于删除类变更传 ``new_api_paths``（接口在新版中存在才算修改）。
        """
        # 规则 1：接口层级节点由路径集合对比统一处理，跳过
        if self._is_path_method_node(diff_path):
            return

        api_path = self._extract_api_path_from_diff_path(diff_path)
        method = self._extract_http_method_from_change_path(diff_path)

        is_parameter = "parameters" in diff_path
        is_field = ("properties" in diff_path or "schema" in diff_path) and not is_parameter
        in_paths = bool(api_path)

        if is_parameter:
            # 只有接口在「对应方向」仍存在时才算参数变更（否则是接口整体新增/删除的附带项）
            if api_path in existing_api_paths:
                if new_value:
                    report.added_parameters.append(diff_path)
                else:
                    report.removed_parameters.append(diff_path)
                self._append_modified_operation(
                    report,
                    {
                        "path": api_path,
                        "change_path": diff_path,
                        "method": method,
                        "old_value": old_value,
                        "new_value": new_value,
                    },
                )
        elif is_field:
            if api_path in existing_api_paths:
                if new_value:
                    report.added_fields.append(diff_path)
                else:
                    report.removed_fields.append(diff_path)
                self._append_modified_operation(
                    report,
                    {
                        "path": api_path,
                        "change_path": diff_path,
                        "method": method,
                        "old_value": old_value,
                        "new_value": new_value,
                    },
                )
        elif in_paths:
            # paths 下的其他值变更（description、summary、operationId 等）
            if api_path in existing_api_paths:
                self._append_modified_operation(
                    report,
                    {
                        "path": api_path,
                        "change_path": diff_path,
                        "method": method,
                        "old_value": old_value,
                        "new_value": new_value,
                    },
                )
        else:
            # paths 之外的变更（info、servers、components 等顶层字段）
            if old_value and new_value:
                report.other_changes.append(f"{diff_path}: {old_value} -> {new_value}")
            elif new_value:
                report.other_changes.append(f"{diff_path}: (新增) {new_value}")
            else:
                report.other_changes.append(f"{diff_path}: (删除) {old_value}")

    @staticmethod
    def _append_added_operation(report: ChangeReport, api_path: str, method: str) -> None:
        """追加新增操作并同步兼容字段。"""
        clean_path = (api_path or "").strip()
        clean_method = (method or "").strip().upper()
        if not clean_path or not clean_method:
            return
        if clean_path not in report.added_apis:
            report.added_apis.append(clean_path)
        report.added_api_methods.setdefault(clean_path, clean_method)
        if not any(
            op.get("path") == clean_path and op.get("method") == clean_method
            for op in report.added_api_operations
        ):
            report.added_api_operations.append({"path": clean_path, "method": clean_method})

    @staticmethod
    def _append_removed_operation(report: ChangeReport, api_path: str, method: str) -> None:
        """追加删除操作并同步兼容字段。"""
        clean_path = (api_path or "").strip()
        clean_method = (method or "").strip().upper()
        if not clean_path or not clean_method:
            return
        if clean_path not in report.removed_apis:
            report.removed_apis.append(clean_path)
        if not any(
            op.get("path") == clean_path and op.get("method") == clean_method
            for op in report.removed_api_operations
        ):
            report.removed_api_operations.append({"path": clean_path, "method": clean_method})

    @staticmethod
    def _append_modified_operation(report: ChangeReport, change: dict[str, Any]) -> None:
        """追加修改操作，按 path+method+change_path 去重。"""
        api_path = str(change.get("path", "") or "").strip()
        method = str(change.get("method", "") or "").strip().upper()
        change_path = str(change.get("change_path", "") or "").strip()
        if not api_path:
            return
        exists = any(
            (item.get("path", "") == api_path)
            and (str(item.get("method", "") or "").strip().upper() == method)
            and (item.get("change_path", "") == change_path)
            for item in report.modified_apis
        )
        if exists:
            return

        normalized = dict(change)
        normalized["path"] = api_path
        normalized["method"] = method
        report.modified_apis.append(normalized)

    def detect(self, old_json: dict[str, Any], new_json: dict[str, Any]) -> ChangeReport:
        """检测两个 Swagger JSON 之间的变更（返回结构化数据）

        Args:
            old_json: 旧的 Swagger JSON
            new_json: 新的 Swagger JSON

        Returns:
            ChangeReport: 变更报告（结构化数据）
        """
        diff = DeepDiff(old_json, new_json, ignore_order=False, verbose_level=2, view="tree")

        report = ChangeReport()

        if not diff:
            return report

        old_path_methods = self._collect_path_methods_map(old_json)
        new_path_methods = self._collect_path_methods_map(new_json)
        old_api_paths = set(old_path_methods.keys())
        new_api_paths = set(new_path_methods.keys())

        # 接口操作（path + method）粒度的新增/删除，通过路径集合对比得出
        for api_path in sorted(new_api_paths):
            for method in sorted(new_path_methods[api_path] - old_path_methods.get(api_path, set())):
                self._append_added_operation(report, api_path, method)

        for api_path in sorted(old_api_paths):
            for method in sorted(old_path_methods[api_path] - new_path_methods.get(api_path, set())):
                self._append_removed_operation(report, api_path, method)

        # 新增项（字典键新增）：existing = old_api_paths，接口在旧版存在才算修改而非新增附带
        for item in diff.get("dictionary_item_added", set()):
            self._classify_and_record_diff_item(
                report, item.path(), old_value="", new_value="(新增)", existing_api_paths=old_api_paths
            )

        # 删除项（字典键删除）：existing = new_api_paths，接口在新版存在才算修改而非删除附带
        for item in diff.get("dictionary_item_removed", set()):
            self._classify_and_record_diff_item(
                report, item.path(), old_value="(删除)", new_value="", existing_api_paths=new_api_paths
            )

        # 列表项新增（iterable_item_added）：同字典新增，existing = old_api_paths
        for item in diff.get("iterable_item_added", set()):
            self._classify_and_record_diff_item(
                report, item.path(), old_value="", new_value="(新增)", existing_api_paths=old_api_paths
            )

        # 列表项删除（iterable_item_removed）：同字典删除，existing = new_api_paths
        for item in diff.get("iterable_item_removed", set()):
            self._classify_and_record_diff_item(
                report, item.path(), old_value="(删除)", new_value="", existing_api_paths=new_api_paths
            )

        # 值变更（values_changed）：接口在新旧版都存在，existing 用 new_api_paths 即可
        for item in diff.get("values_changed", set()):
            self._classify_and_record_diff_item(
                report,
                item.path(),
                old_value=str(item.t1)[:200],
                new_value=str(item.t2)[:200],
                existing_api_paths=new_api_paths,
            )

        # 类型变更（type_changes）：同值变更
        for item in diff.get("type_changes", set()):
            self._classify_and_record_diff_item(
                report,
                item.path(),
                old_value=str(item.t1)[:200],
                new_value=str(item.t2)[:200],
                existing_api_paths=new_api_paths,
            )

        report.__post_init__()
        return report

    def format_to_text(self, report: ChangeReport) -> str:
        """将变更报告格式化为文本（用于人类阅读）

        Args:
            report: 变更报告

        Returns:
            str: 格式化的文本报告
        """
        if not report.has_changes():
            return "无变更"

        lines = ["=== API 变更报告 ===\n"]
        has_detail_section = False

        # 统计信息
        if report.summary.get("total_changes", 0) > 0:
            lines.append(f"变更总数: {report.summary['total_changes']}\n")

        # 新增接口（优先使用 path+method 操作级数据）
        if report.added_api_operations or report.added_apis:
            has_detail_section = True
            lines.append("【新增接口】")
            if report.added_api_operations:
                seen_added_ops: set[tuple[str, str]] = set()
                for op in sorted(
                    report.added_api_operations,
                    key=lambda x: (str(x.get("path", "")), str(x.get("method", ""))),
                ):
                    api_path = str(op.get("path", "") or "").strip()
                    method = str(op.get("method", "") or "").strip().upper()
                    if not api_path:
                        continue
                    dedupe_key = (api_path, method)
                    if dedupe_key in seen_added_ops:
                        continue
                    seen_added_ops.add(dedupe_key)
                    lines.append(f"  + {method} {api_path}" if method else f"  + {api_path}")
            else:
                added_api_paths = set()
                for api_path in report.added_apis:
                    if api_path:
                        added_api_paths.add(api_path)
                for api_path in sorted(added_api_paths):
                    method = (report.added_api_methods.get(api_path, "") or "").strip().upper()
                    lines.append(f"  + {method} {api_path}" if method else f"  + {api_path}")
            lines.append("")

        # 删除接口（优先使用 path+method 操作级数据）
        if report.removed_api_operations or report.removed_apis:
            has_detail_section = True
            lines.append("【删除接口】")
            if report.removed_api_operations:
                seen_removed_ops: set[tuple[str, str]] = set()
                for op in sorted(
                    report.removed_api_operations,
                    key=lambda x: (str(x.get("path", "")), str(x.get("method", ""))),
                ):
                    api_path = str(op.get("path", "") or "").strip()
                    method = str(op.get("method", "") or "").strip().upper()
                    if not api_path:
                        continue
                    dedupe_key = (api_path, method)
                    if dedupe_key in seen_removed_ops:
                        continue
                    seen_removed_ops.add(dedupe_key)
                    lines.append(f"  - {method} {api_path}" if method else f"  - {api_path}")
            else:
                for api_path in sorted(set(report.removed_apis)):
                    lines.append(f"  - {api_path}")
            lines.append("")

        # 修改接口（去重，按 path+method 展示）
        if report.modified_apis:
            has_detail_section = True
            lines.append("【修改接口】")
            modified_ops: set[tuple[str, str]] = set()
            for change in report.modified_apis:
                api_path = change.get("path", change.get("change_path", ""))
                if api_path and api_path != "unknown":
                    method = str(change.get("method", "") or "").strip().upper()
                    modified_ops.add((str(api_path), method))
            for api_path, method in sorted(modified_ops, key=lambda x: (x[0], x[1])):
                lines.append(f"  ~ {method} {api_path}" if method else f"  ~ {api_path}")
            lines.append("")
        elif report.added_parameters or report.removed_parameters or report.added_fields or report.removed_fields:
            # 兜底：当仅存在参数/字段统计但缺少 modified_apis 时，仍输出接口级明细，避免“有总数无明细”
            fallback_paths: dict[tuple[str, str], dict[str, int]] = {}
            for diff_path in (
                list(report.added_parameters)
                + list(report.removed_parameters)
                + list(report.added_fields)
                + list(report.removed_fields)
            ):
                api_path = self._extract_api_path_from_diff_path(str(diff_path))
                method = self._extract_http_method_from_change_path(str(diff_path))
                if not api_path:
                    continue
                key = (api_path, method)
                if key not in fallback_paths:
                    fallback_paths[key] = {
                        "param_add": 0,
                        "param_remove": 0,
                        "field_add": 0,
                        "field_remove": 0,
                    }
                if diff_path in report.added_parameters:
                    fallback_paths[key]["param_add"] += 1
                elif diff_path in report.removed_parameters:
                    fallback_paths[key]["param_remove"] += 1
                elif diff_path in report.added_fields:
                    fallback_paths[key]["field_add"] += 1
                elif diff_path in report.removed_fields:
                    fallback_paths[key]["field_remove"] += 1

            if fallback_paths:
                has_detail_section = True
                lines.append("【修改接口】")
                for (api_path, method), counters in sorted(
                    fallback_paths.items(), key=lambda x: (x[0][0], x[0][1])
                ):
                    lines.append(f"  ~ {method} {api_path}" if method else f"  ~ {api_path}")
                    details: list[str] = []
                    if counters["param_add"] > 0:
                        details.append(f"参数新增 {counters['param_add']} 处")
                    if counters["param_remove"] > 0:
                        details.append(f"参数删除 {counters['param_remove']} 处")
                    if counters["field_add"] > 0:
                        details.append(f"字段新增 {counters['field_add']} 处")
                    if counters["field_remove"] > 0:
                        details.append(f"字段删除 {counters['field_remove']} 处")
                    if details:
                        lines.append(f"    变更详情: {'，'.join(details)}")
                lines.append("")

        # 其它（含 MD5 已变但 DeepDiff 未归类的说明、首次基线等）
        if report.other_changes:
            has_detail_section = True
            lines.append("【其它变更】")
            for item in report.other_changes:
                lines.append(f"  • {item}")
            lines.append("")

        # 最后兜底：有变更总数但未渲染出任何明细段落，避免落库仅两行文本
        if report.summary.get("total_changes", 0) > 0 and not has_detail_section:
            lines.append("【其它变更】")
            lines.append(
                "  • 检测到结构化变更统计，但未能渲染路径级明细；请通过 MCP docs 资源核对最新接口定义。"
            )
            lines.append("")

        return "\n".join(lines)
