"""列出模块用例

MCP 用例：列出所有可用的模块（只返回活跃且提供服务的模块）。
"""

from app.domain.models.module import Module
from app.infrastructure.adapters.database_repo import DatabaseRepository


class ListModulesUseCase:
    """列出模块用例

    从数据库获取模块列表，只返回 is_active=1 AND manual_control=1 的模块。
    确保 LLM 永远不会接触到未经人工审核的接口。

    Attributes:
        db_repo: 数据库仓库实例
    """

    def __init__(self, db_repo: DatabaseRepository):
        """初始化用例

        Args:
            db_repo: 数据库仓库实例
        """
        self.db_repo = db_repo

    def execute(self, project_name: str | None = None) -> list[Module]:
        """执行用例

        从数据库获取模块列表，只返回活跃且提供服务的模块。

        Args:
            project_name: 项目名，默认使用配置中的 default 项目。

        Returns:
            List[Module]: 模块列表（只包含 is_active=1 AND manual_control=1 的模块）
        """
        # 调用数据库仓库，默认只返回活跃且提供服务的模块
        # get_modules(include_inactive=False) 会过滤，只返回 is_active=1 AND manual_control=1
        modules = self.db_repo.get_modules(include_inactive=False, project_name=project_name)
        return modules
