# 开发任务清单 (TODO)

## 📋 任务状态说明

- ⬜ 待开始 (Pending)
- 🔄 进行中 (In Progress)
- ✅ 已完成 (Completed)
- ⏸️ 已暂停 (Paused)
- ❌ 已取消 (Cancelled)

---

## 🔴 最高优先级（核心中的核心）

### 模块同步与显示（第一步：获取模块并在 GUI 显示）

#### ⬜ 任务 1: 编写 ServiceDiscovery 测试 (TDD)
- **文件**: `tests/integration/test_service_discovery.py`
- **功能**: 测试服务发现功能
- **测试用例**:
  - [ ] `test_discover_modules`: 测试从 `/swagger-resources` 获取模块列表并同步到数据库
  - [ ] `test_discover_new_modules`: 测试识别新增模块
  - [ ] `test_discover_removed_modules`: 测试识别删除的模块（标记为不活跃）
- **依赖**: pytest, respx, sqlite3
- **测试数据**: `tests/integration/fixtures/swagger_resources.json`

#### ⬜ 任务 2: 实现 ServiceDiscovery
- **文件**: `app/infrastructure/adapters/service_discovery.py`
- **功能**: 服务自动发现
- **要求**:
  - [ ] 访问 `/swagger-resources` 获取 API Group 列表
  - [ ] 解析 JSON，提取 `name` 和 `location`
  - [ ] 识别新增的模块（插入到 `api_modules` 表）
  - [ ] 识别删除的模块（标记 `is_active=0`）
  - [ ] 更新 `last_check_time`
- **依赖**: httpx, DatabaseRepository
- **测试**: 运行任务 1 的测试

#### ⬜ 任务 3: 编写 DatabaseRepository 测试 (TDD)
- **文件**: `tests/integration/test_database_repo.py`
- **功能**: 测试数据库操作
- **测试用例**:
  - [ ] `test_get_modules`: 测试查询所有模块
  - [ ] `test_insert_module`: 测试插入新模块
  - [ ] `test_update_module`: 测试更新模块状态
  - [ ] `test_get_snapshot`: 测试获取快照
- **依赖**: pytest, sqlite3
- **测试数据**: 临时 SQLite 数据库

#### ⬜ 任务 4: 实现 DatabaseRepository
- **文件**: `app/infrastructure/adapters/database_repo.py`
- **功能**: SQLite 数据库操作
- **要求**:
  - [ ] 初始化数据库（执行 schema.sql）
  - [ ] 模块管理方法:
    - `get_modules() -> List[Module]`: 查询所有模块
    - `insert_module(name: str) -> None`: 插入新模块
    - `update_module_status(name: str, is_active: bool) -> None`: 更新模块状态
    - `update_module_check_time(name: str) -> None`: 更新检查时间
  - [ ] 快照管理方法（后续实现）
  - [ ] 变更日志方法（后续实现）
  - [ ] 订阅管理方法（后续实现）
- **依赖**: sqlite3, database/schema.sql
- **测试**: 运行任务 3 的测试

#### ⬜ 任务 5: 编写 ListModulesUseCase 测试 (TDD)
- **文件**: `tests/unit/test_list_modules.py`
- **功能**: 测试列出模块用例
- **测试用例**:
  - [ ] `test_list_all_modules`: 测试返回所有模块
  - [ ] `test_list_only_active_modules`: 测试只返回活跃模块
- **依赖**: pytest, DatabaseRepository (Mock)
- **测试**: 单元测试

#### ⬜ 任务 6: 实现 ListModulesUseCase
- **文件**: `app/application/use_cases/list_modules.py`
- **功能**: 列出所有模块
- **要求**:
  - [ ] 调用 DatabaseRepository.get_modules()
  - [ ] 返回模块列表（包含名称、状态、检查时间）
  - [ ] 过滤不活跃模块（可选）
- **依赖**: DatabaseRepository
- **测试**: 运行任务 5 的测试

#### ⬜ 任务 7: 编写 RefreshRegistryUseCase 测试 (TDD)
- **文件**: `tests/unit/test_refresh_registry.py`
- **功能**: 测试刷新注册表用例
- **测试用例**:
  - [ ] `test_refresh_registry`: 测试手动触发服务发现
- **依赖**: pytest, ServiceDiscovery (Mock)
- **测试**: 单元测试

#### ⬜ 任务 8: 实现 RefreshRegistryUseCase
- **文件**: `app/application/use_cases/refresh_registry.py`
- **功能**: 手动触发服务发现
- **要求**:
  - [ ] 调用 ServiceDiscovery.discover_and_sync()
  - [ ] 返回同步结果（成功/失败）
- **依赖**: ServiceDiscovery
- **测试**: 运行任务 7 的测试

#### ⬜ 任务 9: 编写 Streamlit 管理面板测试 (TDD)
- **文件**: `tests/integration/test_admin_gui.py`
- **功能**: 测试管理面板功能
- **测试用例**:
  - [ ] `test_admin_dashboard_display_modules`: 测试显示模块列表
  - [ ] `test_admin_dashboard_refresh_modules`: 测试一键同步功能
- **依赖**: pytest, streamlit.testing (或 playwright)
- **测试**: 集成测试

#### ⬜ 任务 10: 实现 Streamlit 管理面板 - 大盘概览
- **文件**: `app/interfaces/web/admin.py`
- **功能**: 管理面板 - 大盘概览页面
- **要求**:
  - [ ] 使用 Streamlit 构建 Web 界面
  - [ ] 表格显示所有模块:
    - 模块名称
    - 状态（活跃/不活跃）
    - 最后检查时间
    - 接口数量（后续实现）
  - [ ] 调用 ListModulesUseCase 获取数据
  - [ ] 支持刷新按钮（调用 RefreshRegistryUseCase）
- **依赖**: streamlit, ListModulesUseCase, RefreshRegistryUseCase
- **测试**: 运行任务 9 的测试，手动验证界面

### 三级查询功能（防止 Token 爆炸）

#### ⬜ 任务 1: 实现文件仓库 - 文档加载

- **文件**: `app/infrastructure/adapters/file_repo.py`
- **功能**: 加载 JSON 格式的 Swagger/OpenAPI 文档到内存
- **要求**:
  - [ ] 支持 Swagger 2.0
  - [ ] 一次性加载到内存（缓存机制）
  - [ ] 错误处理（文件不存在、格式错误）
- **依赖**: 无
- **测试**: 文档加载测试

#### ⬜ 任务 2: 实现文件仓库 - Level 1 查询（目录）

- **文件**: `app/infrastructure/adapters/file_repo.py`
- **功能**: `get_catalog()` - 返回模块名列表
- **要求**:
  - [ ] 按 tag 分组
  - [ ] 返回格式: `["User", "Order", "Payment"]`
  - [ ] 性能: < 100ms
- **依赖**: 任务 1
- **测试**: 目录查询测试

#### ⬜ 任务 3: 实现文件仓库 - Level 2 查询（列表）

- **文件**: `app/infrastructure/adapters/file_repo.py`
- **功能**: `get_api_list(module: str)` - 返回模块下的 API 列表
- **要求**:
  - [ ] 返回格式: `[{"path": "/api/users/{id}", "method": "GET", "summary": "..."}]`
  - [ ] 性能: < 200ms
- **依赖**: 任务 1
- **测试**: 列表查询测试

#### ⬜ 任务 4: 实现文件仓库 - Level 3 查询（详情）

- **文件**: `app/infrastructure/adapters/file_repo.py`
- **功能**: `get_api_detail(path: str, method: str)` - 返回完整 API 定义
- **要求**:
  - [ ] 返回完整的 JSON Schema 参数定义
  - [ ] 包含 parameters, request_body_schema, responses
  - [ ] 性能: < 300ms
- **依赖**: 任务 1
- **测试**: 详情查询测试

#### ⬜ 任务 5: 实现 GetCatalogUseCase（Level 1）

- **文件**: `app/application/use_cases/get_catalog.py`
- **功能**: 获取 API 目录
- **要求**:
  - [ ] 调用 FileApiRepository.get_catalog()
  - [ ] 返回 ApiCatalog 实体
- **依赖**: 任务 2, 领域层实体
- **测试**: 用例测试

#### ⬜ 任务 6: 实现 GetApiListUseCase（Level 2）

- **文件**: `app/application/use_cases/get_api_list.py`
- **功能**: 获取模块下的 API 列表
- **要求**:
  - [ ] 调用 FileApiRepository.get_api_list()
  - [ ] 返回 ApiList 实体
- **依赖**: 任务 3, 领域层实体
- **测试**: 用例测试

#### ⬜ 任务 7: 实现 GetApiDetailUseCase（Level 3）

- **文件**: `app/application/use_cases/get_api_detail.py`
- **功能**: 获取完整的 API 定义
- **要求**:
  - [ ] 调用 FileApiRepository.get_api_detail()
  - [ ] 返回 ApiDefinition 实体
- **依赖**: 任务 4, 领域层实体
- **测试**: 用例测试

### 路径参数替换（关键实现）

#### ⬜ 任务 8: 实现路径参数替换逻辑

- **文件**: `app/application/use_cases/invoke_api.py`
- **功能**: 正确替换路径中的 `{variable}`
- **要求**:
  - [ ] 使用 `string.Template` 或正则表达式
  - [ ] ❌ 不能使用简单的 `replace`
  - [ ] 准确匹配 `{variable}` 并替换
  - [ ] 剩余参数放入 Query Params
  - [ ] 编写详细测试用例
- **依赖**: 领域层实体
- **测试**: 路径参数替换测试（关键）

### API 调用功能

#### ⬜ 任务 9: 实现 InvokeApiUseCase - 核心逻辑

- **文件**: `app/application/use_cases/invoke_api.py`
- **功能**: 调用指定的 API
- **要求**:
  - [ ] 查询 API 定义
  - [ ] 验证参数（简化验证）
  - [ ] 构建完整请求 URL（使用任务 8）
  - [ ] 应用限流装饰器
  - [ ] 执行请求
  - [ ] 处理响应和异常
- **依赖**: 任务 8, ApiRepository, ApiExecutor, 限流装饰器
- **测试**: API 调用测试

---

## 🟡 高优先级

### HTTP 执行器

#### ⬜ 任务 10: 实现 HTTP 执行器 - 基础功能

- **文件**: `app/infrastructure/adapters/http_executor.py`
- **功能**: 使用 httpx 发送异步 HTTP 请求
- **要求**:
  - [ ] 支持所有 HTTP 方法
  - [ ] 异步请求
  - [ ] 请求超时控制
- **依赖**: httpx, 配置模块
- **测试**: HTTP 请求测试（Mock）

#### ⬜ 任务 11: 实现 HTTP 执行器 - 认证注入

- **文件**: `app/infrastructure/adapters/http_executor.py`
- **功能**: 自动注入认证 Token
- **要求**:
  - [ ] 从配置读取 Token
  - [ ] 自动添加到请求头
  - [ ] 支持自定义 Header 名称和前缀
- **依赖**: 任务 10, 配置模块
- **测试**: 认证注入测试

#### ⬜ 任务 12: 实现 HTTP 执行器 - 异常处理

- **文件**: `app/infrastructure/adapters/http_executor.py`
- **功能**: 统一异常处理
- **要求**:
  - [ ] HTTP 4xx 转换为友好提示
  - [ ] HTTP 5xx 转换为友好提示
  - [ ] 网络超时处理
  - [ ] 连接失败处理
- **依赖**: 任务 10
- **测试**: 异常处理测试

#### ⬜ 任务 13: 实现 HTTP 执行器 - 响应大小限制

- **文件**: `app/infrastructure/adapters/http_executor.py`
- **功能**: 响应大小限制（50KB 硬截断）
- **要求**:
  - [ ] 硬截断: `str(response_body)[:50000]`
  - [ ] 超过时追加: `"...(truncated, size > 50KB)"`
- **依赖**: 任务 10
- **测试**: 响应大小限制测试

### MCP Server 实现

#### ⬜ 任务 14: 实现 MCP Resources

- **文件**: `app/interfaces/mcp/server.py`
- **功能**: 定义 MCP Resources
- **要求**:
  - [ ] `api://map`: 调用 GetCatalogUseCase
  - [ ] `api://list/{module}`: 调用 GetApiListUseCase
  - [ ] `api://detail/{path}/{method}`: 调用 GetApiDetailUseCase
- **依赖**: 任务 5, 6, 7, fastmcp
- **测试**: MCP Resources 测试

#### ⬜ 任务 15: 实现 MCP Tools

- **文件**: `app/interfaces/mcp/server.py`
- **功能**: 定义 MCP Tools
- **要求**:
  - [ ] `call_api`: 调用 InvokeApiUseCase
  - [ ] 参数验证和转换
  - [ ] 错误处理和格式化
- **依赖**: 任务 9, fastmcp
- **测试**: MCP Tools 测试

---

## 🟡 高优先级（前置阻塞任务）

### 领域层（必须先完成，其他任务依赖于此）

#### ⬜ 任务 19: 定义领域实体

- **文件**: `app/domain/entities.py`
- **功能**: 定义业务实体
- **要求**:
  - [ ] ApiCatalog
  - [ ] ApiList
  - [ ] ApiDefinition
  - [ ] ApiResult
  - [ ] 使用 pydantic 定义
- **依赖**: pydantic
- **测试**: 实体序列化/反序列化测试
- **⚠️ 重要**: 这是前置阻塞任务，文件仓库等适配器依赖于此

#### ⬜ 任务 20: 定义端口接口

- **文件**: `app/domain/ports/api_repository.py`, `app/domain/ports/api_executor.py`
- **功能**: 定义接口规范
- **要求**:
  - [ ] ApiRepository 接口
  - [ ] ApiExecutor 接口
  - [ ] 完整的类型提示
- **依赖**: 无（纯接口定义）
- **测试**: 接口定义测试（类型检查）
- **⚠️ 重要**: 这是前置阻塞任务，适配器必须实现这些接口

### 配置和容器（基础设施基础）

#### ⬜ 任务 17: 实现配置管理

- **文件**: `app/infrastructure/config.py`
- **功能**: 环境变量配置管理
- **要求**:
  - [ ] 使用 pydantic-settings
  - [ ] 支持从 `.env` 文件加载
  - [ ] 支持环境变量覆盖
  - [ ] 提供合理的默认值
- **依赖**: pydantic-settings, python-dotenv
- **测试**: 配置加载测试

#### ⬜ 任务 18: 实现依赖注入容器

- **文件**: `app/infrastructure/container.py`
- **功能**: 依赖注入容器（单例模式）
- **要求**:
  - [ ] 初始化所有组件
  - [ ] 提供全局访问点
  - [ ] 初始化顺序正确
- **依赖**: 任务 17, 任务 19, 任务 20, 所有适配器和用例
- **测试**: 容器初始化测试

## 🟢 中优先级

### 限流功能

#### ⬜ 任务 16: 实现限流装饰器

- **文件**: `app/application/decorators/ratelimit.py`
- **功能**: 使用 aiolimiter 实现异步限流
- **要求**:
  - [ ] 装饰器模式实现
  - [ ] 使用 `async with limiter:` 实现排队等待（自动挂起，无需显式队列）
  - [ ] 超时处理（30秒）
- **依赖**: aiolimiter
- **测试**: 限流功能测试、并发测试
- **⚠️ 重要说明**:
  - aiolimiter 的"排队等待"是通过 `async with limiter:` 自动实现的
  - Python 的 await 机制会自动挂起请求，无需手动实现 Queue 数据结构
  - 防止过度设计

---

## ⚪ 低优先级

### 应用入口

#### ⬜ 任务 21: 实现应用入口

- **文件**: `app/main.py`
- **功能**: 启动 FastMCP 服务器
- **要求**:
  - [ ] 加载配置
  - [ ] 初始化 Container
  - [ ] 验证 Swagger 文档存在
  - [ ] 启动 FastMCP 服务器（SSE 模式）
  - [ ] 处理启动错误
- **依赖**: 任务 18, fastmcp, uvicorn
- **测试**: 启动测试

### Docker 配置

#### ⬜ 任务 22: 编写 Dockerfile

- **文件**: `Dockerfile`
- **功能**: Docker 镜像构建
- **要求**:
  - [ ] 基于 python:3.11-slim
  - [ ] 安装依赖
  - [ ] 复制代码
  - [ ] 设置启动命令
- **依赖**: 无
- **测试**: Docker 构建测试

#### ⬜ 任务 23: 编写 docker-compose.yml

- **文件**: `docker-compose.yml`
- **功能**: Docker Compose 配置
- **要求**:
  - [ ] 简化配置（开发环境）
  - [ ] 挂载 data/ 目录
  - [ ] 挂载 .env 文件
- **依赖**: 任务 22
- **测试**: docker-compose 启动测试

### 文档和系统提示词

#### ⬜ 任务 24: 完善 README.md

- **文件**: `README.md`
- **功能**: 项目使用说明
- **要求**:
  - [ ] 项目介绍
  - [ ] 快速开始指南
  - [ ] 配置说明
  - [ ] 使用示例
- **依赖**: 无

#### ⬜ 任务 25: 编写系统提示词 (.cursorrules)

- **文件**: `.cursorrules`
- **功能**: 明确告诉 LLM 如何使用三级查询接口
- **要求**:
  - [ ] 明确说明：必须先调用 `api://map` 获取模块列表
  - [ ] 明确说明：然后调用 `api://list/{module}` 获取 API 列表
  - [ ] 明确说明：最后调用 `api://detail/{path}/{method}` 获取完整定义
  - [ ] 明确禁止：严禁猜测参数，必须严格按照三级查询流程
  - [ ] 说明：这是 API 助手，必须遵守查询流程
- **依赖**: 任务 14（MCP Resources 实现后）
- **测试**: 通过 LLM 测试验证提示词有效性
- **⚠️ 重要**: 即使实现了三级查询接口，如果 LLM 不知道使用流程，仍然无法正常工作

---

## 📊 任务统计

- **总任务数**: 25
- **最高优先级**: 9 个（核心功能）
- **高优先级**: 8 个（重要功能 + 前置阻塞任务）
- **中优先级**: 1 个（限流功能）
- **低优先级**: 7 个（辅助功能）

## 🎯 建议开发顺序

1. **阶段 1（前置阻塞）**: 任务 19, 20（领域层 - 必须先完成）
2. **阶段 2（基础设施）**: 任务 17, 18（配置和容器）
3. **阶段 3（适配器）**: 任务 1-4, 10-13（基础设施适配器）
4. **阶段 4（应用层）**: 任务 16, 5-7, 8-9（应用层核心功能）
5. **阶段 5（接口层）**: 任务 14-15, 21, 25（接口层 + 系统提示词）
6. **阶段 6（集成部署）**: 任务 22-24（集成与部署）

**⚠️ 重要**: 领域层（任务 19, 20）是前置阻塞任务，必须最先完成，因为其他所有任务都依赖于此。

## 📝 注意事项

1. **领域层优先**（任务 19, 20）：这是前置阻塞任务，必须最先完成，所有适配器都依赖于此
2. **路径参数替换**（任务 8）是关键实现，必须使用 `string.Template`，不能简单 `replace`
3. **三级查询**（任务 1-7）是核心中的核心，防止 Token 爆炸
4. **系统提示词**（任务 25）必须编写，否则 LLM 不知道如何使用三级查询接口
5. **参数验证**（任务 9）要简化，利用 LLM 自我修正能力
6. **响应大小限制**（任务 13）必须实现，防止 IDE 崩溃
7. **错误信息**要详细，帮助 LLM 自我修正
8. **限流排队**（任务 16）：使用 `async with limiter:` 即可，无需手动实现队列
