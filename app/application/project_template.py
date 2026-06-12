"""新项目接入时的默认策略常量（与库表默认值保持一致）。"""

# 每项目-模块保留的 OpenAPI 快照历史条数（与 ``api_projects.snapshot_history_keep`` 默认一致）
DEFAULT_SNAPSHOT_HISTORY_KEEP: int = 10

# 通知正文模板键（当前实现仅 ``simple_default`` 一种）
DEFAULT_NOTIFICATION_TEMPLATE_KEY: str = "simple_default"
