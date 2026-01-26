"""变更检测工具函数

提供结构化的变更检测功能，返回结构化数据以便后续处理。
"""
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional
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


def detect_changes(old_json: Dict[str, Any], new_json: Dict[str, Any]) -> ChangeReport:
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
    
    # 检测新增的接口
    if 'dictionary_item_added' in diff:
        added = diff['dictionary_item_added']
        paths = [item.path() for item in added]
        
        # 分离接口路径和其他路径
        api_paths = [p for p in paths if 'paths' in p and p.count("'") >= 2]
        parameter_paths = [p for p in paths if 'parameters' in p]
        field_paths = [p for p in paths if 'properties' in p or 'schema' in p]
        other_paths = [
            p for p in paths
            if p not in api_paths and p not in parameter_paths and p not in field_paths
        ]
        
        # 提取接口路径（格式：root['paths']['/api/user']['get']）
        for path in api_paths:
            # 尝试提取接口路径和方法
            parts = path.split("'")
            if len(parts) >= 4:
                api_path = parts[3]  # 例如：/api/user
                if api_path.startswith('/'):
                    report.added_apis.append(api_path)
        
        # 提取参数路径
        for path in parameter_paths:
            if 'parameters' in path:
                report.added_parameters.append(path)
        
        # 提取字段路径
        for path in field_paths:
            if 'properties' in path or 'schema' in path:
                report.added_fields.append(path)
        
        # 其他路径
        report.other_changes.extend(other_paths)
    
    # 检测删除的接口
    if 'dictionary_item_removed' in diff:
        removed = diff['dictionary_item_removed']
        paths = [item.path() for item in removed]
        
        # 分离接口路径和其他路径
        api_paths = [p for p in paths if 'paths' in p and p.count("'") >= 2]
        parameter_paths = [p for p in paths if 'parameters' in p]
        field_paths = [p for p in paths if 'properties' in p or 'schema' in p]
        other_paths = [
            p for p in paths
            if p not in api_paths and p not in parameter_paths and p not in field_paths
        ]
        
        # 提取接口路径
        for path in api_paths:
            parts = path.split("'")
            if len(parts) >= 4:
                api_path = parts[3]
                if api_path.startswith('/'):
                    report.removed_apis.append(api_path)
        
        # 提取参数路径
        for path in parameter_paths:
            if 'parameters' in path:
                report.removed_parameters.append(path)
        
        # 提取字段路径
        for path in field_paths:
            if 'properties' in path or 'schema' in path:
                report.removed_fields.append(path)
        
        # 其他路径
        report.other_changes.extend(other_paths)
    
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


def format_change_report_to_text(report: ChangeReport) -> str:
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
    
    # 新增接口
    if report.added_apis:
        lines.append("【新增接口】")
        for api_path in report.added_apis:
            lines.append(f"  + {api_path}")
        lines.append("")
    
    # 删除接口
    if report.removed_apis:
        lines.append("【删除接口】")
        for api_path in report.removed_apis:
            lines.append(f"  - {api_path}")
        lines.append("")
    
    # 修改接口
    if report.modified_apis:
        lines.append("【修改接口】")
        for change in report.modified_apis:
            lines.append(f"  ~ {change.get('path', change.get('change_path', 'unknown'))}")
            if 'old_value' in change and 'new_value' in change:
                lines.append(f"    旧值: {change['old_value']}")
                lines.append(f"    新值: {change['new_value']}")
        lines.append("")
    
    # 新增参数
    if report.added_parameters:
        lines.append("【新增参数/字段】")
        for param_path in report.added_parameters:
            lines.append(f"  + {param_path}")
        lines.append("")
    
    # 删除参数
    if report.removed_parameters:
        lines.append("【删除参数/字段】")
        for param_path in report.removed_parameters:
            lines.append(f"  - {param_path}")
        lines.append("")
    
    # 新增字段
    if report.added_fields:
        lines.append("【新增响应字段】")
        for field_path in report.added_fields:
            lines.append(f"  + {field_path}")
        lines.append("")
    
    # 删除字段
    if report.removed_fields:
        lines.append("【删除响应字段】")
        for field_path in report.removed_fields:
            lines.append(f"  - {field_path}")
        lines.append("")
    
    # 其他变更
    if report.other_changes:
        lines.append("【其他变更】")
        for change in report.other_changes[:10]:  # 限制显示数量
            lines.append(f"  ? {change}")
        if len(report.other_changes) > 10:
            lines.append(f"  ... 还有 {len(report.other_changes) - 10} 个其他变更")
        lines.append("")
    
    return "\n".join(lines)


def format_change_report_for_email(report: ChangeReport, module_name: str) -> Dict[str, str]:
    """将变更报告格式化为邮件内容
    
    Args:
        report: 变更报告
        module_name: 模块名
        
    Returns:
        Dict[str, str]: 包含 subject 和 body 的字典
    """
    text_content = format_change_report_to_text(report)
    
    # 生成主题（包含变更统计）
    change_count = report.summary.get("total_changes", 0)
    subject = f"【API 变更通知】模块 {module_name} 发生 {change_count} 处接口变动"
    
    body = f"""
您好，

检测到模块 {module_name} 的 API 接口发生变更，详情如下：

{text_content}

请及时检查并更新相关代码。

此致
API Gateway MCP Server
    """.strip()
    
    return {"subject": subject, "body": body}


def format_change_report_for_feishu(report: ChangeReport, module_name: str) -> Dict[str, Any]:
    """将变更报告格式化为飞书消息内容
    
    Args:
        report: 变更报告
        module_name: 模块名
        
    Returns:
        Dict[str, Any]: 飞书消息格式
    """
    # 生成简要统计
    summary_lines = [
        f"模块: {module_name}",
        f"变更总数: {report.summary.get('total_changes', 0)}",
    ]
    
    if report.summary.get("added_apis", 0) > 0:
        summary_lines.append(f"新增接口: {report.summary['added_apis']}")
    if report.summary.get("removed_apis", 0) > 0:
        summary_lines.append(f"删除接口: {report.summary['removed_apis']}")
    if report.summary.get("modified_apis", 0) > 0:
        summary_lines.append(f"修改接口: {report.summary['modified_apis']}")
    
    summary_text = "\n".join(summary_lines)
    
    # 详细内容（截断，避免消息过长）
    text_content = format_change_report_to_text(report)
    if len(text_content) > 1000:
        text_content = text_content[:1000] + "\n...(内容过长，已截断)"
    
    full_text = f"【API 变更通知】\n\n{summary_text}\n\n变更详情:\n{text_content}"
    
    return {
        "msg_type": "text",
        "content": {
            "text": full_text
        }
    }
