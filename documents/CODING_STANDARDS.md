# 代码规范文档

## 1. Python 代码风格

### 1.1 基本规范

- **Python 版本**: 3.11+
- **代码风格**: 遵循 PEP 8
- **行长度**: 最大 100 字符（推荐 88 字符）
- **缩进**: 使用 4 个空格，不使用 Tab
- **导入顺序**: 
  1. 标准库
  2. 第三方库
  3. 本地应用/库

### 1.2 类型提示

- **必须使用类型提示**: 所有函数、方法、类属性都必须有类型提示
- **使用 `typing` 模块**: 对于复杂类型，使用 `typing` 模块
- **可选类型**: 使用 `Optional[T]` 或 `T | None` (Python 3.10+)
- **示例**:
  ```python
  from typing import List, Optional, Dict, Any
  
  def process_data(data: Dict[str, Any]) -> Optional[List[str]]:
      ...
  ```

## 2. 文档字符串规范（Google Style）

### 2.1 基本要求

**所有公共类、函数、方法都必须有文档字符串**，使用 Google Style 格式。

### 2.2 类文档字符串

```python
class MyClass:
    """类的简短描述（一行）
    
    类的详细描述（多行，可选）。
    说明类的用途、使用场景等。
    
    Attributes:
        attr1 (type): 属性1的描述
        attr2 (type): 属性2的描述
    
    Example:
        >>> obj = MyClass()
        >>> obj.method()
    """
```

**对于 Pydantic 模型**，必须在文档中列出所有字段：

```python
class ApiDefinition(BaseModel):
    """API 完整定义（Level 3 返回）
    
    包含 API 的完整信息，包括参数、请求体、响应等。
    
    Attributes:
        operation_id (str): 操作 ID，唯一标识符
        path (str): API 路径，例如 "/api/users/{id}"
        method (str): HTTP 方法，例如 "GET", "POST"
        summary (str): API 摘要，简短描述
        description (Optional[str]): API 详细描述
        parameters (List[Parameter]): 参数列表
        request_body_schema (Optional[Dict[str, Any]]): 请求体 schema
        responses (Dict[str, Any]): 响应定义，key 为状态码
    """
```

### 2.3 函数/方法文档字符串

```python
def function_name(param1: str, param2: int = 10) -> bool:
    """函数的简短描述（一行）
    
    函数的详细描述（多行，可选）。
    说明函数的功能、使用场景等。
    
    Args:
        param1: 参数1的描述
        param2: 参数2的描述，默认值为 10
    
    Returns:
        返回值的描述，说明返回值的类型和含义
    
    Raises:
        ValueError: 当参数无效时抛出
        KeyError: 当键不存在时抛出
    
    Example:
        >>> result = function_name("test", 20)
        >>> print(result)
        True
    """
```

### 2.4 异常类文档字符串

```python
class CustomError(Exception):
    """异常类的简短描述
    
    说明异常的使用场景、何时抛出等。
    
    Attributes:
        message (str): 错误消息
        code (int): 错误代码（如果有）
    
    Args:
        message: 错误消息
        code: 可选的错误代码
    
    Raises:
        CustomError: 当特定条件不满足时抛出
    """
```

### 2.5 模块文档字符串

每个模块文件开头应该有模块文档字符串：

```python
"""模块的简短描述

模块的详细描述。
说明模块的用途、主要功能等。
"""
```

## 3. 命名规范

### 3.1 变量和函数

- **变量名**: 使用 `snake_case`
- **函数名**: 使用 `snake_case`
- **常量**: 使用 `UPPER_SNAKE_CASE`
- **私有变量/函数**: 使用单下划线前缀 `_private`

### 3.2 类

- **类名**: 使用 `PascalCase`
- **异常类**: 以 `Error` 结尾

### 3.3 模块和包

- **模块名**: 使用 `snake_case`
- **包名**: 使用 `snake_case`

## 4. 代码组织

### 4.1 文件结构

```python
"""模块文档字符串"""

# 标准库导入
import os
from typing import List, Optional

# 第三方库导入
from pydantic import BaseModel

# 本地导入
from app.domain.models import ApiDefinition

# 常量
CONSTANT_VALUE = 100

# 类定义
class MyClass:
    ...

# 函数定义
def my_function():
    ...
```

### 4.2 类组织

- 类属性在前
- `__init__` 方法在前
- 公共方法在前
- 私有方法在后
- `@property` 装饰器的方法在前

## 5. 异常处理

### 5.1 使用领域异常

- **必须使用领域异常**: 不要直接抛出 `Exception` 或 `ValueError`
- **继承 DomainError**: 所有领域异常必须继承 `DomainError`
- **提供详细信息**: 异常消息应该清晰、有用

```python
# ✅ 正确
from app.domain.exceptions import ApiNotFoundError

raise ApiNotFoundError(path="/api/users/123", method="GET")

# ❌ 错误
raise ValueError("API not found")
```

### 5.2 异常处理

```python
try:
    result = some_operation()
except SpecificError as e:
    # 处理特定异常
    logger.error(f"Operation failed: {e}")
    raise
except Exception as e:
    # 处理其他异常
    logger.error(f"Unexpected error: {e}")
    raise DomainError(f"Unexpected error: {e}") from e
```

## 6. 类型检查

### 6.1 使用 mypy

- 所有代码应该通过 mypy 类型检查
- 配置 mypy 严格模式

### 6.2 类型注解

```python
# ✅ 正确
def process(data: Dict[str, Any]) -> Optional[List[str]]:
    ...

# ❌ 错误
def process(data):
    ...
```

## 7. 测试规范

### 7.1 测试文件命名

- 测试文件: `test_*.py` 或 `*_test.py`
- 测试类: `Test*`
- 测试方法: `test_*`

### 7.2 测试文档

每个测试应该有文档字符串说明测试的目的：

```python
def test_api_not_found():
    """测试当 API 不存在时抛出 ApiNotFoundError"""
    ...
```

## 8. 注释规范

### 8.1 代码注释

- **行内注释**: 使用 `#`，与代码至少间隔 2 个空格
- **块注释**: 用于解释复杂的逻辑
- **TODO 注释**: 使用 `# TODO: 描述`

### 8.2 文档字符串 vs 注释

- **文档字符串**: 用于说明"做什么"（what）
- **注释**: 用于说明"为什么"（why）和"怎么做"（how）

```python
def complex_algorithm(data: List[int]) -> int:
    """计算数据的复杂算法
    
    Args:
        data: 输入数据列表
    
    Returns:
        计算结果
    """
    # 使用快速排序算法，因为数据量大时性能更好
    sorted_data = quick_sort(data)
    ...
```

## 9. 导入规范

### 9.1 导入顺序

1. 标准库
2. 第三方库
3. 本地应用/库

每组之间空一行。

### 9.2 导入方式

```python
# ✅ 推荐：明确导入
from typing import List, Dict, Optional

# ✅ 可以：导入整个模块（如果使用频繁）
import logging

# ❌ 避免：通配符导入
from typing import *
```

## 10. 代码检查工具

### 10.1 仓库内实际配置（以文件为准）

- **Ruff**：lint + format，配置见项目根目录 **`pyproject.toml`** 中 `[tool.ruff]`。
- **Mypy**：配置见 **`pyproject.toml`** 中 `[tool.mypy]`。**`scripts/check_dev.ps1`** 对 **`app`** 整包做类型检查；少数占位模块在 `overrides` 中暂跳过，待实现后收紧。
- **统一入口**：PowerShell 执行 **`.\scripts\check_dev.ps1`**（需先 `pip install -r requirements-dev.txt`）。可选参数：`-SkipMypy`、`-DocstringStrict`（docstring 待办非空则失败）。
- **文档字符串**：`python scripts/generate_docstring_todo.py`；`--strict` 用于门禁。
- **长函数报告（可选）**：`python scripts/report_long_functions.py --threshold 80`

### 10.2 历史说明（仅供参考）

早期文档曾示例 **flake8** + **setup.cfg**；若与 **`pyproject.toml`** 冲突，**以 pyproject 与 check_dev 为准**。

## 11. 项目特定规范

### 11.1 DDD 架构规范

- **领域层**: 只包含业务逻辑，不依赖基础设施
- **端口接口**: 使用抽象基类（ABC）
- **适配器**: 实现端口接口
- **用例**: 编排业务流程

### 11.2 异常使用

- 领域层使用 `DomainError` 及其子类
- 基础设施层可以捕获领域异常并转换
- 接口层负责将异常转换为用户友好的消息

### 11.3 配置管理

- 所有配置通过 `Settings` 类管理
- 使用环境变量和 `.env` 文件
- 提供合理的默认值

## 12. 代码审查清单

提交代码前检查：

- [ ] 所有公共类、函数、方法都有文档字符串
- [ ] 文档字符串使用 Google Style 格式
- [ ] 所有函数都有类型提示
- [ ] 代码通过 **Ruff** 检查（`ruff check` / `ruff format --check`）
- [ ] 代码通过 **check_dev** 中的 **mypy**（`python -m mypy app`）
- [ ] 异常使用领域异常类
- [ ] 测试覆盖关键功能
- [ ] 没有硬编码的配置值

## 13. 示例代码

### 13.1 完整的类示例

```python
"""模块文档字符串"""
from typing import List, Optional
from pydantic import BaseModel, Field
from app.domain.exceptions import ApiNotFoundError


class ApiDefinition(BaseModel):
    """API 完整定义
    
    包含 API 的完整信息，用于 Level 3 查询返回。
    
    Attributes:
        operation_id (str): 操作 ID，唯一标识符
        path (str): API 路径
        method (str): HTTP 方法
        summary (str): API 摘要
        parameters (List[Parameter]): 参数列表
    """
    
    operation_id: str = Field(..., description="操作 ID")
    path: str = Field(..., description="API 路径")
    method: str = Field(..., description="HTTP 方法")
    summary: str = Field(..., description="API 摘要")
    parameters: List[Parameter] = Field(default_factory=list)
    
    def validate(self) -> bool:
        """验证 API 定义是否有效
        
        Returns:
            True 如果定义有效，否则 False
        
        Raises:
            InvalidApiDefinitionError: 当定义无效时
        """
        ...
```

### 13.2 完整的函数示例

```python
async def get_api_detail(path: str, method: str) -> Optional[ApiDefinition]:
    """获取 API 详细定义
    
    根据路径和方法查询 API 的完整定义信息。
    
    Args:
        path: API 路径，例如 "/api/users/{id}"
        method: HTTP 方法，例如 "GET", "POST"
    
    Returns:
        ApiDefinition 对象，如果找到；否则返回 None
    
    Raises:
        ApiNotFoundError: 当 API 不存在时（某些实现可能抛出）
        DocumentParseError: 当文档解析失败时
    """
    ...
```

## 14. 工具和自动化

### 14.1 自动生成文档字符串

可以使用以下工具自动生成或检查文档字符串：

- **pydocstyle**: 检查文档字符串风格
- **docformatter**: 格式化文档字符串
- **sphinx**: 生成 API 文档

### 14.2 IDE 配置

**VS Code**:
- 安装 Python 扩展
- 配置自动生成文档字符串的快捷键

**PyCharm**:
- 使用 `Ctrl+Alt+D` 自动生成文档字符串
- 配置模板为 Google Style

## 15. 参考资源

- [Google Python Style Guide](https://google.github.io/styleguide/pyguide.html)
- [PEP 8 -- Style Guide for Python Code](https://pep8.org/)
- [PEP 257 -- Docstring Conventions](https://www.python.org/dev/peps/pep-0257/)
- [Pydantic Documentation](https://docs.pydantic.dev/)

---

**最后更新**: 2026-01-16
