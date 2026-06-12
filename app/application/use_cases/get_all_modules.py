"""获取所有模块用例

用于管理界面显示所有模块（包括不活跃的）。
"""

from app.domain.models.module import Module
from app.infrastructure.adapters.database_repo import DatabaseRepository


class GetAllModulesUseCase:
    """获取所有模块用例

    从数据库获取所有模块列表，包括不活跃的模块。
    用于管理界面展示，与 ListModulesUseCase 不同，这里返回所有模块。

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

        从数据库获取所有模块列表（包括不活跃的）。

        Args:
            project_name: 项目名，默认使用配置中的 default 项目。

        Returns:
            List[Module]: 所有模块列表
        """
        # 使用 include_inactive=True 获取所有模块
        modules = self.db_repo.get_modules(include_inactive=True, project_name=project_name)
        return modules
