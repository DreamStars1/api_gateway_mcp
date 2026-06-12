"""切换服务状态用例

用于在管理界面中开启/关闭模块的服务状态。
"""

from app.infrastructure.adapters.database_repo import DatabaseRepository


class ToggleServiceUseCase:
    """切换服务状态用例

    用于更新模块的 manual_control 状态，控制模块是否暴露给 MCP 客户端。

    Attributes:
        db_repo: 数据库仓库实例
    """

    def __init__(self, db_repo: DatabaseRepository):
        """初始化用例

        Args:
            db_repo: 数据库仓库实例
        """
        self.db_repo = db_repo

    def execute(self, module_name: str, enable: bool, project_name: str | None = None) -> None:
        """执行用例

        切换模块的服务状态。

        Args:
            module_name: 模块名称
            enable: 是否启用服务（True=发布给 MCP，False=仅管理员可见）
            project_name: 项目名，默认使用配置中的 default 项目。
        """
        self.db_repo.update_manual_control(module_name, enable, project_name=project_name)
