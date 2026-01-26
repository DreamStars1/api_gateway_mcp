"""监控服务

负责定时执行服务发现和变更检测，并在检测到变更时发送通知。
"""
import json
import hashlib
import httpx
from typing import Dict, Any, Optional

from app.infrastructure.adapters.database_repo import DatabaseRepository
from app.infrastructure.adapters.service_discovery import ServiceDiscovery
from app.infrastructure.adapters.change_detector import ChangeDetector
from app.infrastructure.adapters.notification_service import NotificationService


class MonitorService:
    """监控服务
    
    负责定时执行服务发现和变更检测，并在检测到变更时发送通知。
    """
    
    def __init__(
        self,
        base_url: str,
        db_repo: DatabaseRepository,
        notification_service: NotificationService
    ):
        """初始化监控服务
        
        Args:
            base_url: Swagger 服务的基础 URL
            db_repo: 数据库仓库实例
            notification_service: 通知服务实例
        """
        self.base_url = base_url
        self.db_repo = db_repo
        self.notification_service = notification_service
        self.service_discovery = ServiceDiscovery(base_url=base_url, db_repo=db_repo)
        self.change_detector = ChangeDetector()
    
    async def run_service_discovery(self, auto_detect_changes: bool = False) -> Dict[str, Any]:
        """执行服务发现
        
        访问 /swagger-resources 获取 API Group 列表，并同步到数据库。
        
        Args:
            auto_detect_changes: 是否在服务发现后自动执行变更检测，默认 False
        
        Returns:
            Dict[str, Any]: 执行结果，如果 auto_detect_changes=True，包含变更检测结果
        """
        await self.service_discovery.discover_and_sync()
        
        result = {
            "service_discovery": "completed"
        }
        
        # 如果启用了自动变更检测，执行变更检测
        if auto_detect_changes:
            change_result = await self.run_change_detection()
            result["change_detection"] = change_result
        
        return result
    
    def _calculate_hash(self, content: str) -> str:
        """计算内容的 MD5 哈希值
        
        Args:
            content: 要计算哈希的内容
            
        Returns:
            str: MD5 哈希值
        """
        return hashlib.md5(content.encode('utf-8')).hexdigest()
    
    async def _fetch_swagger_json(self, module_name: str) -> Optional[Dict[str, Any]]:
        """获取模块的 Swagger JSON
        
        通过访问 /swagger-resources 获取模块的 location，然后获取完整的 Swagger JSON。
        
        Args:
            module_name: 模块名
            
        Returns:
            Optional[Dict[str, Any]]: Swagger JSON 对象，如果获取失败则返回 None
        """
        try:
            # 1. 获取 swagger-resources 列表
            url = f"{self.base_url}/swagger-resources"
            async with httpx.AsyncClient(trust_env=False) as client:
                response = await client.get(url, timeout=10.0)
                response.raise_for_status()
                resources = response.json()
            
            # 2. 查找指定模块的 location
            module_location = None
            for resource in resources:
                if resource.get("name") == module_name:
                    module_location = resource.get("location")
                    break
            
            if not module_location:
                # 模块不存在
                return None
            
            # 3. 构建完整的 Swagger URL
            if module_location.startswith("http://") or module_location.startswith("https://"):
                # 如果 location 是完整 URL，直接使用
                swagger_url = module_location
                # 注意：如果 location 中包含 localhost，在 Docker 环境中可能无法访问
                # 这通常由后端服务配置决定，这里不做替换
            elif module_location.startswith("/"):
                swagger_url = f"{self.base_url}{module_location}"
            else:
                swagger_url = f"{self.base_url}/{module_location}"
            
            # 4. 获取 Swagger JSON
            async with httpx.AsyncClient(trust_env=False) as client:
                response = await client.get(swagger_url, timeout=10.0)
                response.raise_for_status()
                swagger_json = response.json()
            
            return swagger_json
            
        except (httpx.HTTPError, httpx.RequestError, KeyError, ValueError) as e:
            # 获取失败，记录日志但不抛出异常（允许其他模块继续检测）
            print(f"[MonitorService] 获取模块 {module_name} 的 Swagger JSON 失败: {e}")
            return None
    
    async def check_module_changes(self, module_name: str) -> bool:
        """检查模块的变更
        
        Args:
            module_name: 模块名
            
        Returns:
            bool: 如果检测到变更并发送了通知，返回 True；否则返回 False
        """
        # 1. 获取当前 Swagger JSON
        current_json = await self._fetch_swagger_json(module_name)
        if current_json is None:
            # 如果获取失败，跳过
            return False
        
        # 2. 计算当前内容的哈希
        current_content = json.dumps(current_json, ensure_ascii=False, sort_keys=True)
        current_hash = self._calculate_hash(current_content)
        
        # 3. 获取上一次快照的哈希
        old_hash = self.db_repo.get_snapshot_hash(module_name)
        
        # 4. 如果哈希相同，跳过变更检测（性能优化）
        if old_hash == current_hash:
            return False
        
        # 5. 获取上一次快照
        old_json = self.db_repo.get_snapshot(module_name)
        
        # 6. 如果这是第一次快照，只保存，不检测变更
        if old_json is None:
            self.db_repo.save_snapshot(module_name, current_content, current_hash)
            return False
        
        # 7. 检测变更
        change_report = self.change_detector.detect(old_json, current_json)
        
        # 8. 如果没有变更（理论上不应该发生，因为 hash 不同），跳过
        if not change_report.has_changes():
            # 更新快照（可能只是格式变化）
            self.db_repo.save_snapshot(module_name, current_content, current_hash)
            return False
        
        # 9. 保存变更日志
        diff_text = self.change_detector.format_to_text(change_report)
        self.db_repo.save_change_log(module_name, diff_text)
        
        # 10. 更新快照
        self.db_repo.save_snapshot(module_name, current_content, current_hash)
        
        # 11. 查找订阅者
        subscribers = self.db_repo.get_subscribers(module_name)
        
        # 12. 发送通知
        if subscribers:
            await self.notification_service.notify_subscribers(
                module_name,
                change_report,
                subscribers
            )
        
        return True
    
    async def run_change_detection(self) -> Dict[str, int]:
        """执行变更检测
        
        遍历所有活跃模块，检测变更并发送通知。
        
        Returns:
            Dict[str, int]: 检测结果统计，包含 checked_modules 和 changed_modules
        """
        # 获取所有活跃模块
        modules = self.db_repo.get_modules(include_inactive=False)
        
        checked_modules = 0
        changed_modules = 0
        
        for module in modules:
            checked_modules += 1
            if await self.check_module_changes(module.name):
                changed_modules += 1
        
        return {
            "checked_modules": checked_modules,
            "changed_modules": changed_modules
        }
    
    async def run_full_check(self) -> Dict[str, Any]:
        """执行完整的检查流程
        
        包括服务发现和变更检测。
        
        Returns:
            Dict[str, Any]: 检查结果统计
        """
        # 1. 执行服务发现（自动执行变更检测）
        result = await self.run_service_discovery(auto_detect_changes=True)
        
        return result
