---
name: python-dev-api-gateway
description: Develops and modifies Python code for this OpenAPI-MCP-Gateway repository following its hexagonal architecture, module layout, docstring/comment conventions, and testing workflow. Use when implementing Python features, refactoring modules, fixing bugs, adding use cases/adapters, or writing tests in this repo.
---

# Python Dev for API Gateway

## 适用场景

当用户在本仓库提出以下请求时应用本 skill：

- 新增或重构 Python 模块
- 修复应用层、领域层、基础设施层问题
- 补充文档字符串、注释、类型提示
- 为 use case / adapter / service 增加测试

## 仓库结构与分层落位

优先遵循六边形架构目录边界，按职责放置代码：

- `app/interfaces/`: 协议和入口层（MCP Server、管理 UI），只做输入输出转换
- `app/application/`: 用例编排、服务、装饰器，不承载基础设施细节
- `app/domain/`: 领域模型、端口接口、领域异常，不依赖基础设施实现
- `app/infrastructure/`: 适配器、配置、容器、外部系统集成
- `tests/`: 测试代码（优先集成行为，再补单元边界）

新增代码前先判断“这是业务规则还是外部集成”：

- 业务规则 -> `domain` / `application`
- HTTP/DB/通知/配置 -> `infrastructure`
- MCP tool/resource 绑定 -> `interfaces/mcp`

## 编码规范（仓库约定）

严格执行 `documents/CODING_STANDARDS.md`：

- Python 3.11+，PEP 8，4 空格缩进
- 所有函数、方法、公共属性补全类型提示
- 公共类/函数/方法必须使用 Google Style 文档字符串
- 导入顺序：标准库 -> 第三方 -> 本地模块（组间空行）
- 命名统一：`snake_case` / `PascalCase` / `UPPER_SNAKE_CASE`

## 注释与文档字符串策略（Google Style）

参考仓库现有风格（如 `app/application/services/monitor_service.py`）并强制执行：

- 文件开头提供模块级文档字符串，说明职责
- 公共类和公共方法使用 Google Style 文档字符串
- 函数/方法至少包含 `Args`、`Returns`；有异常路径时补 `Raises`
- 类文档字符串在有重要属性时补 `Attributes`
- 需要演示调用方式时补 `Example`
- 注释主要解释“为什么这样做”，避免复述代码本身
- 对多步骤流程可使用编号注释（如 `# 1.`, `# 2.`）提升可读性
- 禁止仅用一行自然语言替代结构化文档字符串（除私有极短函数外）

### 文档字符串自动检查（必须执行）

本仓库提供了逐模块文档字符串检查脚本，应用本 skill 时必须执行：

- 运行命令：`python scripts/generate_docstring_todo.py`
- 输出文件：`documents/TODO_DOCSTRING_BY_MODULE.md`
- 通过标准：输出文件中不应存在 `- [ ]` 待办项

若仍存在待办：

1. 按文件逐项补齐 Google Style 文档字符串（优先公共类/函数/方法）
2. 重新运行 `python scripts/generate_docstring_todo.py`
3. 直到待办清零后再结束本次实现

## 开发流程

1. 识别需求对应的分层与目录
2. 先改领域接口与模型，再改应用编排，最后补基础设施实现
3. 保持向内依赖，不让 `domain` 反向依赖 `infrastructure`
4. 为关键路径补测试（正常流 + 错误流 + 边界条件）
5. 运行并通过本仓库测试脚本

## 测试与验证

优先执行：

- `tests/run_tests.ps1`
- `python scripts/generate_docstring_todo.py`（并确认 `documents/TODO_DOCSTRING_BY_MODULE.md` 无 `- [ ]`）

必要时补充：

- 受影响目录对应的 `pytest` 用例
- 类型和风格检查（若仓库已配置）

## 输出要求

当应用本 skill 输出实现结果时：

- 明确说明修改了哪些文件与原因
- 标注该变更处于哪一层（interfaces/application/domain/infrastructure）
- 说明测试覆盖和验证命令
- 若存在限制（无法本地运行依赖等），给出可执行的后续验证步骤

## 快速检查清单

- [ ] 代码落位符合分层边界
- [ ] 公共 API 有 Google Style 文档字符串
- [ ] 已运行 `python scripts/generate_docstring_todo.py`（若追求零待办可加 `--strict` 或跑 `.\scripts\check_dev.ps1 -DocstringStrict`）
- [ ] 已运行 **`.\scripts\check_dev.ps1`**（或等价：`ruff check` / `ruff format --check` / `mypy app` / `pytest`）
- [ ] 函数签名有类型提示
- [ ] 使用领域异常而非裸 `Exception`
- [ ] 关键路径有测试或明确测试计划

## 合入前自检

大改动或涉及库表/MCP 暴露面时，在回复中显式确认：

- [ ] 未扩大 diff：无无关文件、无顺手大重构
- [ ] 多项目维度：`project_name` 与 `api_snapshots` / `change_logs` 键一致；未引入仅 `UNIQUE(module_name)` 类旧约束假设
- [ ] 展示层时间：用户可见时间用 `app.application.utils.datetime_display`，库内仍为 UTC
- [ ] 通知/邮件：`interfaces` 仅编排，解析与正文拼装应在 `application`（可参考 `change_log_notification_digest`）

