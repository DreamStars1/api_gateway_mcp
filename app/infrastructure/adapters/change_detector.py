"""变更检测器

负责对比两个 Swagger JSON，识别变更并生成结构化报告。
"""
from dataclasses import dataclass, field
from typing import Dict, Any, List
from deepdiff import DeepDiff


@dataclass
class ChangeReport:
    """变更报告数据结构
    
    Attributes:
        added_apis: 新增的接口路径列表
        removed_apis: 删除的接口路径列表
        modified_apis: 修改的接口列表，每个元素包含路径、旧值、新值
        added_parameters: 新增的参数路径列表
        removed_parameters: 删除的参数路径列表
        added_fields: 新增的字段路径列表（响应 schema）
        removed_fields: 删除的字段路径列表（响应 schema）
        other_changes: 其他类型的变更（无法分类的）
        summary: 统计信息，包含各类变更的数量
    """
    added_apis: List[str] = field(default_factory=list)
    removed_apis: List[str] = field(default_factory=list)
    modified_apis: List[Dict[str, Any]] = field(default_factory=list)
    added_parameters: List[str] = field(default_factory=list)
    removed_parameters: List[str] = field(default_factory=list)
    added_fields: List[str] = field(default_factory=list)
    removed_fields: List[str] = field(default_factory=list)
    other_changes: List[str] = field(default_factory=list)
    summary: Dict[str, int] = field(default_factory=dict)
    
    def __post_init__(self):
        """计算统计信息"""
        self.summary = {
            "added_apis": len(self.added_apis),
            "removed_apis": len(self.removed_apis),
            "modified_apis": len(self.modified_apis),
            "added_parameters": len(self.added_parameters),
            "removed_parameters": len(self.removed_parameters),
            "added_fields": len(self.added_fields),
            "removed_fields": len(self.removed_fields),
            "other_changes": len(self.other_changes),
            "total_changes": (
                len(self.added_apis) +
                len(self.removed_apis) +
                len(self.modified_apis) +
                len(self.added_parameters) +
                len(self.removed_parameters) +
                len(self.added_fields) +
                len(self.removed_fields) +
                len(self.other_changes)
            )
        }
    
    def has_changes(self) -> bool:
        """判断是否有变更"""
        return self.summary.get("total_changes", 0) > 0
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式（用于 JSON 序列化）"""
        return {
            "added_apis": self.added_apis,
            "removed_apis": self.removed_apis,
            "modified_apis": self.modified_apis,
            "added_parameters": self.added_parameters,
            "removed_parameters": self.removed_parameters,
            "added_fields": self.added_fields,
            "removed_fields": self.removed_fields,
            "other_changes": self.other_changes,
            "summary": self.summary
        }


class ChangeDetector:
    """变更检测器
    
    负责对比两个 Swagger JSON，识别变更并生成结构化报告。
    """
    
    def detect(self, old_json: Dict[str, Any], new_json: Dict[str, Any]) -> ChangeReport:
        """检测两个 Swagger JSON 之间的变更（返回结构化数据）
        
        Args:
            old_json: 旧的 Swagger JSON
            new_json: 新的 Swagger JSON
            
        Returns:
            ChangeReport: 变更报告（结构化数据）
        """
        # 使用 view='tree' 模式，返回对象树而不是字符串路径
        # 这样才能使用 .path()、.t1、.t2 等属性
        diff = DeepDiff(old_json, new_json, ignore_order=False, verbose_level=2, view='tree')
        
        report = ChangeReport()
        
        if not diff:
            return report
        
        # 获取旧 JSON 中的所有接口路径（用于判断是新增接口还是参数变更）
        old_api_paths = set()
        if 'paths' in old_json:
            old_api_paths = set(old_json['paths'].keys())
        
        new_api_paths = set()
        if 'paths' in new_json:
            new_api_paths = set(new_json['paths'].keys())
        
        # 检测新增的接口（路径在旧 JSON 中不存在）
        truly_new_apis = new_api_paths - old_api_paths
        for api_path in truly_new_apis:
            report.added_apis.append(api_path)
        
        # 检测删除的接口（路径在新 JSON 中不存在）
        truly_removed_apis = old_api_paths - new_api_paths
        for api_path in truly_removed_apis:
            report.removed_apis.append(api_path)
        
        # 检测新增的接口（从 DeepDiff 结果中提取，但需要过滤掉已存在的接口）
        if 'dictionary_item_added' in diff:
            added = diff['dictionary_item_added']
            paths = [item.path() for item in added]
            
            # 分离参数路径、字段路径和其他路径
            parameter_paths = [p for p in paths if 'parameters' in p]
            field_paths = [p for p in paths if ('properties' in p or 'schema' in p) and 'parameters' not in p]
            other_paths = [
                p for p in paths
                if p not in parameter_paths and p not in field_paths
            ]
            
            # 提取参数路径（参数变更）
            for path in parameter_paths:
                if 'parameters' in path:
                    # 检查是否是真正的参数新增（而不是接口新增）
                    # 如果路径包含已存在的接口，则是参数变更
                    parts = path.split("'")
                    if len(parts) >= 4:
                        api_path = parts[3]
                        if api_path in old_api_paths:
                            # 这是现有接口的参数变更
                            report.added_parameters.append(path)
                        # 如果是新接口的参数，已经在 added_apis 中处理了，这里跳过
            
            # 提取字段路径（响应 schema 变更）
            for path in field_paths:
                if 'properties' in path or 'schema' in path:
                    report.added_fields.append(path)
            
            # 其他路径
            report.other_changes.extend(other_paths)
        
        # ⚠️ 关键修复：处理可迭代对象（列表）项添加 (Iterable Item Added)
        # Swagger 的 parameters 是一个列表，新增参数会出现在这里！
        if 'iterable_item_added' in diff:
            added = diff['iterable_item_added']
            for item in added:
                path_str = item.path()
                # path_str 示例: "root['paths']['/api/user']['get']['parameters'][1]"
                
                # 检查是否是参数列表中的新增
                if 'parameters' in path_str:
                    # 提取接口路径
                    parts = path_str.split("'")
                    if len(parts) >= 4:
                        api_path = parts[3]
                        if api_path.startswith('/'):
                            # 检查是否是现有接口的参数变更
                            if api_path in old_api_paths:
                                # 这是现有接口的参数变更
                                report.added_parameters.append(path_str)
                                # 同时标记接口为已修改
                                if not any(m.get('path') == api_path for m in report.modified_apis):
                                    report.modified_apis.append({
                                        "path": api_path,
                                        "change_path": path_str,
                                        "old_value": "",
                                        "new_value": f"新增参数: {path_str}"
                                    })
                            # 如果是新接口的参数，已经在 added_apis 中处理了，这里跳过
                
                # 检查是否是响应 schema 中的字段新增
                elif 'properties' in path_str or 'schema' in path_str:
                    # 提取接口路径（如果可能）
                    parts = path_str.split("'")
                    if len(parts) >= 4:
                        api_path = parts[3]
                        if api_path.startswith('/') and api_path in old_api_paths:
                            report.added_fields.append(path_str)
        
        # 检测删除的参数和字段（从 DeepDiff 结果中提取）
        if 'dictionary_item_removed' in diff:
            removed = diff['dictionary_item_removed']
            paths = [item.path() for item in removed]
            
            # 分离参数路径、字段路径和其他路径
            parameter_paths = [p for p in paths if 'parameters' in p]
            field_paths = [p for p in paths if ('properties' in p or 'schema' in p) and 'parameters' not in p]
            other_paths = [
                p for p in paths
                if p not in parameter_paths and p not in field_paths
            ]
            
            # 提取参数路径（参数删除）
            for path in parameter_paths:
                if 'parameters' in path:
                    # 检查是否是真正的参数删除（而不是接口删除）
                    parts = path.split("'")
                    if len(parts) >= 4:
                        api_path = parts[3]
                        if api_path in new_api_paths:
                            # 这是现有接口的参数删除
                            report.removed_parameters.append(path)
                        # 如果是已删除接口的参数，已经在 removed_apis 中处理了，这里跳过
            
            # 提取字段路径（响应 schema 字段删除）
            for path in field_paths:
                if 'properties' in path or 'schema' in path:
                    report.removed_fields.append(path)
            
            # 其他路径
            report.other_changes.extend(other_paths)
        
        # 处理可迭代对象（列表）项删除 (Iterable Item Removed)
        # Swagger 的 parameters 是一个列表，删除参数会出现在这里！
        if 'iterable_item_removed' in diff:
            removed = diff['iterable_item_removed']
            for item in removed:
                path_str = item.path()
                # path_str 示例: "root['paths']['/api/user']['get']['parameters'][0]"
                
                # 检查是否是参数列表中的删除
                if 'parameters' in path_str:
                    # 提取接口路径
                    parts = path_str.split("'")
                    if len(parts) >= 4:
                        api_path = parts[3]
                        if api_path.startswith('/'):
                            # 检查是否是现有接口的参数删除
                            if api_path in new_api_paths:
                                # 这是现有接口的参数删除
                                report.removed_parameters.append(path_str)
                                # 同时标记接口为已修改
                                if not any(m.get('path') == api_path for m in report.modified_apis):
                                    report.modified_apis.append({
                                        "path": api_path,
                                        "change_path": path_str,
                                        "old_value": f"删除参数: {path_str}",
                                        "new_value": ""
                                    })
                            # 如果是已删除接口的参数，已经在 removed_apis 中处理了，这里跳过
                
                # 检查是否是响应 schema 中的字段删除
                elif 'properties' in path_str or 'schema' in path_str:
                    # 提取接口路径（如果可能）
                    parts = path_str.split("'")
                    if len(parts) >= 4:
                        api_path = parts[3]
                        if api_path.startswith('/') and api_path in new_api_paths:
                            report.removed_fields.append(path_str)
        
        # 检测修改的接口
        if 'values_changed' in diff:
            changed = diff['values_changed']
            for change in changed:
                path = change.path()
                if 'paths' in path:
                    # 尝试提取接口路径
                    parts = path.split("'")
                    if len(parts) >= 4:
                        api_path = parts[3]
                        if api_path.startswith('/'):
                            report.modified_apis.append({
                                "path": api_path,
                                "change_path": path,
                                "old_value": str(change.t1)[:200],  # 限制长度
                                "new_value": str(change.t2)[:200]
                            })
                    else:
                        report.modified_apis.append({
                            "path": path,
                            "change_path": path,
                            "old_value": str(change.t1)[:200],
                            "new_value": str(change.t2)[:200]
                        })
                else:
                    # 其他类型的修改
                    report.other_changes.append(f"{path}: {change.t1} -> {change.t2}")
        
        # 重新计算统计信息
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
        
        # 统计信息
        if report.summary.get("total_changes", 0) > 0:
            lines.append(f"变更总数: {report.summary['total_changes']}\n")
        
        # 新增接口（去重，只显示唯一的接口路径）
        if report.added_apis:
            lines.append("【新增接口】")
            # 提取所有新增的接口路径并去重
            added_api_paths = set()
            for api_path in report.added_apis:
                if api_path:
                    added_api_paths.add(api_path)
            
            # 按字母顺序排序并输出
            for api_path in sorted(added_api_paths):
                lines.append(f"  + {api_path}")
            lines.append("")
        
        # 修改接口（去重，只显示唯一的接口路径）
        if report.modified_apis:
            lines.append("【修改接口】")
            # 提取所有修改的接口路径并去重
            modified_api_paths = set()
            for change in report.modified_apis:
                api_path = change.get('path', change.get('change_path', ''))
                if api_path and api_path != 'unknown':
                    modified_api_paths.add(api_path)
            
            # 按字母顺序排序并输出
            for api_path in sorted(modified_api_paths):
                lines.append(f"  ~ {api_path}")
            lines.append("")
        
        # 不再展示删除接口、参数变更、字段变更等详细信息
        # 只保留新增和修改的接口路径列表
        
        return "\n".join(lines)
