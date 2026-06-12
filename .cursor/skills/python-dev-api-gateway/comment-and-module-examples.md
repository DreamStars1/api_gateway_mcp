# 注释与模块示例

以下模板用于本仓库 Python 文件的快速起手。

## 1) 模块文件模板（Google Style）

```python
"""模块职责一句话说明。

可选：补充模块在六边形架构中的位置和边界。
"""
from typing import Any


class ExampleService:
    """示例服务。

    说明该服务负责的业务流程与输入输出边界。

    Attributes:
        enabled (bool): 是否启用该服务。
    """

    def __init__(self, enabled: bool = True) -> None:
        """初始化服务。

        Args:
            enabled: 服务开关，默认启用。
        """
        self.enabled = enabled

    def run(self, payload: dict[str, Any]) -> bool:
        """执行示例流程。

        Args:
            payload: 输入参数字典。

        Returns:
            是否执行成功。

        Raises:
            DomainError: 当业务校验失败时抛出。

        Example:
            >>> service = ExampleService()
            >>> service.run({"task": "sync"})
            True
        """
        # 先做业务约束校验，再执行核心逻辑，避免无效外部调用。
        return True
```

## 2) 多步骤逻辑注释模板

```python
# 1. 拉取当前快照
# 2. 读取历史快照并计算差异
# 3. 仅在存在变更时写入日志并通知订阅者
```

## 3) 分层落位提示

- 领域对象与端口接口：`app/domain/`
- 用例编排与应用服务：`app/application/`
- 外部依赖实现（DB/HTTP/通知）：`app/infrastructure/adapters/`
- MCP 协议暴露层：`app/interfaces/mcp/`
