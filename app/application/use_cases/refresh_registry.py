"""刷新注册表用例

手动触发服务发现，从配置的文档源同步模块列表到数据库。
"""

from app.infrastructure.adapters.service_discovery import ServiceDiscovery


class RefreshRegistryUseCase:
    """刷新注册表用例

    手动触发服务发现，同步模块列表到数据库。

    Attributes:
        service_discovery: 服务发现实例
    """

    def __init__(self, service_discovery: ServiceDiscovery):
        """初始化用例

        Args:
            service_discovery: 服务发现实例
        """
        self.service_discovery = service_discovery

    async def execute(self) -> tuple[bool, str]:
        """执行用例

        触发服务发现并同步模块列表到数据库。

        Returns:
            Tuple[bool, str]: (成功标志, 消息)
                - 成功时返回 (True, "同步成功")
                - 失败时返回 (False, 错误消息)
        """
        try:
            await self.service_discovery.discover_and_sync()
            return (True, "✅ 模块同步成功")
        except Exception as e:
            error_msg = str(e)
            return (False, f"❌ 同步失败: {error_msg}")
