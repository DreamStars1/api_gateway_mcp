# 开发计划与流程设计

## 1. 开发流程概述

### 1.1 开发阶段

```
需求分析 → 架构设计 → 核心功能开发 → 集成测试 → 部署验证
   ↓           ↓            ↓            ↓           ↓
已完成      已完成      进行中        待开始      待开始
```

### 1.2 开发原则

1. **自底向上**: 先实现基础设施层，再实现应用层，最后实现接口层
2. **核心优先**: 优先实现核心功能（三级查询、API调用）
3. **测试驱动**: 关键功能编写单元测试
4. **迭代开发**: 每个功能模块独立开发、测试、验证

## 2. 开发阶段详细流程

### 阶段 2: 基础设施层（Foundation）

**目标**: 建立项目基础，实现配置管理和依赖注入

**任务清单**:
1. 实现配置管理（`app/infrastructure/config.py`）
2. 实现依赖注入容器（`app/infrastructure/container.py`）
3. 编写配置模块单元测试

**验收标准**:
- [ ] 能够从 `.env` 文件加载配置
- [ ] 配置项有合理的默认值
- [ ] Container 能够正确初始化所有组件

**依赖关系**: 依赖阶段 1（领域层）

### 阶段 1: 领域层（Domain）- 前置阻塞任务

**目标**: 定义业务实体和接口规范

**⚠️ 重要**: 这是前置阻塞任务，必须最先完成。所有适配器和用例都依赖于此。

**任务清单**:
1. 定义领域实体（`app/domain/entities.py`）
   - ApiCatalog
   - ApiList
   - ApiDefinition
   - ApiResult
2. 定义端口接口（`app/domain/ports/`）
   - ApiRepository 接口
   - ApiExecutor 接口
3. 编写实体和接口的单元测试

**验收标准**:
- [ ] 所有实体使用 pydantic 定义
- [ ] 接口定义清晰，包含完整的类型提示
- [ ] 实体能够正确序列化/反序列化

**依赖关系**: 无（这是最基础的层）

### 阶段 3: 基础设施适配器（Adapters）

**目标**: 实现端口接口的具体功能

**依赖关系**: 依赖阶段 1（领域层）和阶段 2（基础设施层）

**任务清单**:
1. 实现文件仓库（`app/infrastructure/adapters/file_repo.py`）
   - 加载 Swagger/OpenAPI 文档
   - 实现三级查询方法
   - 文档缓存机制
2. 实现 HTTP 执行器（`app/infrastructure/adapters/http_executor.py`）
   - 使用 httpx 发送请求
   - 自动注入认证 Token
   - 统一异常处理
   - 响应大小限制
3. 编写适配器的单元测试和集成测试

**验收标准**:
- [ ] 能够正确解析 OpenAPI 3.0 文档
- [ ] 三级查询方法返回正确的数据结构
- [ ] HTTP 请求能够正确转发并处理异常
- [ ] 响应大小限制正常工作

### 阶段 4: 应用层核心功能（Application Core）

**目标**: 实现业务用例和横切关注点

**任务清单**:
1. 实现限流装饰器（`app/application/decorators/ratelimit.py`）
2. 实现三级查询用例
   - GetCatalogUseCase（Level 1）
   - GetApiListUseCase（Level 2）
   - GetApiDetailUseCase（Level 3）
3. 实现 API 调用用例（`app/application/use_cases/invoke_api.py`）
   - 路径参数替换（关键实现）
   - 参数验证（简化版）
   - 请求构建和执行
4. 编写用例的单元测试

**验收标准**:
- [ ] 限流装饰器能够正确限制请求速率
- [ ] 三级查询用例返回正确的数据
- [ ] 路径参数能够正确替换（使用 string.Template）
- [ ] API 调用能够正确转发请求

### 阶段 5: 接口层（Interfaces）

**目标**: 实现 MCP 协议接口和系统提示词

**任务清单**:
1. 实现 MCP Server（`app/interfaces/mcp/server.py`）
   - 定义 Resources（api://map, api://list/{module}, api://detail/{path}/{method}）
   - 定义 Tools（call_api）
   - 消息转换和错误处理
2. 实现应用入口（`app/main.py`）
   - 初始化 Container
   - 启动 FastMCP 服务器（SSE 模式）
3. 编写系统提示词（`.cursorrules`）
   - 明确告诉 LLM 三级查询流程
   - 禁止猜测参数
   - 必须严格遵守查询顺序
4. 编写端到端测试

**验收标准**:
- [ ] MCP Resources 能够正确返回数据
- [ ] MCP Tools 能够正确调用 API
- [ ] 服务器能够正常启动并接受连接
- [ ] 系统提示词能够指导 LLM 正确使用三级查询接口

**⚠️ 重要**: 即使实现了三级查询接口，如果 LLM 不知道使用流程（通过系统提示词），仍然无法正常工作。

### 阶段 6: 集成与部署（Integration）

**目标**: 完成项目集成和部署配置

**任务清单**:
1. 编写 Dockerfile
2. 编写 docker-compose.yml
3. 编写 README.md 使用说明
4. 端到端测试验证
5. 性能测试（可选）

**验收标准**:
- [ ] Docker 镜像能够成功构建
- [ ] docker-compose 能够一键启动
- [ ] 所有功能在容器中正常工作

## 3. 开发任务详细清单

### 3.1 阶段 1: 领域层（前置阻塞任务）

#### 任务 1.1: 配置管理模块
- **文件**: `app/infrastructure/config.py`
- **功能**:
  - 使用 pydantic-settings 定义配置类
  - 支持从 `.env` 文件加载
  - 支持环境变量覆盖
  - 提供合理的默认值
- **依赖**: pydantic-settings, python-dotenv
- **测试**: 配置加载测试、默认值测试

#### 任务 1.2: 依赖注入容器
- **文件**: `app/infrastructure/container.py`
- **功能**:
  - 单例模式实现
  - 初始化所有组件（限流器、适配器、用例）
  - 提供全局访问点
- **依赖**: 配置模块
- **测试**: 容器初始化测试、单例测试

### 3.2 阶段 2: 基础设施层

#### 任务 2.1: 领域实体定义
- **文件**: `app/domain/entities.py`
- **实体**:
  - `ApiCatalog`: 模块列表
  - `ApiList`: API 列表（path, method, summary）
  - `ApiDefinition`: 完整 API 定义
  - `ApiResult`: API 调用结果
- **依赖**: pydantic
- **测试**: 实体序列化/反序列化测试

#### 任务 2.2: 端口接口定义
- **文件**: `app/domain/ports/api_repository.py`, `app/domain/ports/api_executor.py`
- **接口**:
  - `ApiRepository`: get_catalog, get_api_list, get_api_detail, search_apis
  - `ApiExecutor`: execute
- **依赖**: 无（纯接口定义）
- **测试**: 接口定义测试（类型检查）

### 3.3 阶段 3: 基础设施适配器（依赖领域层）

#### 任务 3.1: 文件仓库实现（核心）
- **文件**: `app/infrastructure/adapters/file_repo.py`
- **功能**:
  - 加载 JSON 格式的 Swagger/OpenAPI 文档
  - 一次性加载到内存（缓存）
  - 实现三级查询方法
  - 支持 OpenAPI 3.0（优先），Swagger 2.0（可选）
- **关键实现**:
  - 按 tag 分组构建目录结构
  - 解析 paths 和 operations
  - 提取参数和响应定义
- **依赖**: 领域层实体和接口
- **测试**: 
  - 文档加载测试
  - 三级查询测试
  - 格式兼容性测试

#### 任务 3.2: HTTP 执行器实现
- **文件**: `app/infrastructure/adapters/http_executor.py`
- **功能**:
  - 使用 httpx 发送异步 HTTP 请求
  - 自动注入认证 Token（从配置读取）
  - 统一异常处理（4xx/5xx 转换为友好提示）
  - 请求超时控制
  - 响应大小限制（50KB 硬截断）
- **关键实现**:
  - 异常分类和处理
  - 响应截断逻辑
- **依赖**: httpx, 配置模块, 领域层实体
- **测试**:
  - HTTP 请求测试（Mock）
  - 异常处理测试
  - 响应大小限制测试

### 3.4 阶段 4: 应用层核心功能

#### 任务 4.1: 限流装饰器
- **文件**: `app/application/decorators/ratelimit.py`
- **功能**:
  - 使用 aiolimiter 实现异步限流
  - 装饰器模式应用
  - 排队等待机制
  - 超时处理
- **关键实现**:
  - 异步装饰器实现
  - 超时错误处理
- **依赖**: aiolimiter
- **测试**: 限流功能测试、并发测试

#### 任务 4.2: 三级查询用例（核心中的核心）

**任务 4.2.1: GetCatalogUseCase（Level 1）**
- **文件**: `app/application/use_cases/get_catalog.py`
- **功能**: 获取模块名列表
- **输入**: 无
- **输出**: ApiCatalog
- **依赖**: ApiRepository
- **测试**: 目录查询测试

**任务 4.2.2: GetApiListUseCase（Level 2）**
- **文件**: `app/application/use_cases/get_api_list.py`
- **功能**: 获取模块下的 API 列表
- **输入**: module (str)
- **输出**: ApiList
- **依赖**: ApiRepository
- **测试**: 列表查询测试

**任务 4.2.3: GetApiDetailUseCase（Level 3）**
- **文件**: `app/application/use_cases/get_api_detail.py`
- **功能**: 获取完整的 API 定义
- **输入**: path (str), method (str)
- **输出**: ApiDefinition
- **依赖**: ApiRepository
- **测试**: 详情查询测试

#### 任务 4.3: API 调用用例（关键实现）
- **文件**: `app/application/use_cases/invoke_api.py`
- **功能**: 调用指定的 API
- **输入**: operation_id, path_params, query_params, body
- **输出**: ApiResult
- **关键实现**:
  1. **路径参数替换**（关键）:
     - 使用 `string.Template` 或正则表达式
     - 不能使用简单的 `replace`
     - 准确匹配 `{variable}` 并替换
     - 剩余参数放入 Query Params
  2. **参数验证**（简化）:
     - 基础类型验证
     - 不做过度验证
     - 依赖后端 API 的验证
  3. **请求构建**:
     - 构建完整 URL
     - 设置请求头
     - 构建请求体
  4. **应用限流**:
     - 使用 `@rate_limit` 装饰器
  5. **执行请求**:
     - 调用 ApiExecutor
  6. **处理响应**:
     - 处理成功响应
     - 处理错误响应（透传给 LLM）
- **依赖**: ApiRepository, ApiExecutor, 限流装饰器
- **测试**:
  - 路径参数替换测试（关键）
  - API 调用测试（Mock）
  - 错误处理测试

### 3.5 阶段 5: 接口层

#### 任务 5.1: MCP Server 实现
- **文件**: `app/interfaces/mcp/server.py`
- **功能**:
  - 定义 MCP Resources:
    - `api://map`: 调用 GetCatalogUseCase
    - `api://list/{module}`: 调用 GetApiListUseCase
    - `api://detail/{path}/{method}`: 调用 GetApiDetailUseCase
  - 定义 MCP Tools:
    - `call_api`: 调用 InvokeApiUseCase
  - 消息转换（MCP 协议 ↔ 领域实体）
  - 错误处理和格式化
- **关键实现**:
  - FastMCP Resources 定义
  - FastMCP Tools 定义
  - 错误消息格式化（开发模式详细，生产模式简化）
- **依赖**: fastmcp, 所有用例
- **测试**: MCP 协议测试（端到端）

#### 任务 5.2: 应用入口
- **文件**: `app/main.py`
- **功能**:
  - 加载配置
  - 初始化 Container
  - 验证 Swagger 文档存在
  - 启动 FastMCP 服务器（SSE 模式）
  - 处理启动错误
- **依赖**: fastmcp, uvicorn, Container
- **测试**: 启动测试

### 3.6 阶段 6: 集成与部署

#### 任务 6.1: Docker 配置
- **文件**: `Dockerfile`, `docker-compose.yml`
- **功能**:
  - 构建 Python 3.11 镜像
  - 安装依赖
  - 复制代码
  - 设置启动命令
  - 简化配置（开发环境）
- **测试**: Docker 构建测试

#### 任务 6.2: 文档完善
- **文件**: `README.md`
- **内容**:
  - 项目介绍
  - 快速开始指南
  - 配置说明
  - 使用示例

#### 任务 6.3: 端到端测试
- **文件**: `tests/e2e/`
- **功能**:
  - 完整的 MCP 协议测试
  - 三级查询端到端测试
  - API 调用端到端测试
  - 错误处理测试

## 4. 开发优先级

### 🔴 最高优先级（核心中的核心）

1. **三级查询功能**（阶段 3.1 + 阶段 4.2）
   - 文件仓库实现
   - 三级查询用例
   - 防止 Token 爆炸

2. **路径参数替换**（阶段 4.3）
   - 正确实现路径参数替换
   - 使用 string.Template

3. **API 调用功能**（阶段 4.3）
   - 完整的调用流程
   - 错误处理

### 🟡 高优先级

4. **MCP Server 实现**（阶段 5.1）
   - 定义所有 Resources 和 Tools

5. **HTTP 执行器**（阶段 3.2）
   - 请求转发
   - 异常处理
   - 响应大小限制

### 🟢 中优先级

6. **限流装饰器**（阶段 4.1）
7. **配置和容器**（阶段 1）
8. **领域层**（阶段 2）

### ⚪ 低优先级

9. **Docker 配置**（阶段 6.1）
10. **文档完善**（阶段 6.2）

## 5. 开发检查清单

### 每个任务完成后检查

- [ ] 代码符合架构设计
- [ ] 关键功能有单元测试
- [ ] 代码通过 lint 检查
- [ ] 文档注释完整
- [ ] 错误处理完善

### 每个阶段完成后检查

- [ ] 所有任务完成
- [ ] 单元测试通过
- [ ] 集成测试通过（如有）
- [ ] 代码审查通过
- [ ] 文档更新

### 项目完成检查

- [ ] 所有阶段完成
- [ ] 端到端测试通过
- [ ] Docker 构建成功
- [ ] 文档完整
- [ ] 性能满足要求（开发环境）

## 6. 风险与应对

### 风险 1: 路径参数替换实现错误
- **影响**: 导致 404 错误
- **应对**: 使用 string.Template，编写详细测试

### 风险 2: 三级查询性能问题
- **影响**: 响应时间过长
- **应对**: 文档缓存机制，优化解析逻辑

### 风险 3: MCP 协议兼容性问题
- **影响**: 无法与 IDE 正常通信
- **应对**: 参考 FastMCP 官方文档，编写端到端测试

### 风险 4: 大响应导致 IDE 崩溃
- **影响**: 用户体验差
- **应对**: 实现响应大小限制（50KB）

## 7. 时间估算（参考）

- **阶段 1**: 1-2 天
- **阶段 2**: 1 天
- **阶段 3**: 3-4 天（核心功能）
- **阶段 4**: 4-5 天（核心功能）
- **阶段 5**: 2-3 天
- **阶段 6**: 1-2 天

**总计**: 约 12-17 天（单人开发）

## 8. 下一步行动

1. 开始阶段 1: 实现配置管理和依赖注入容器
2. 准备测试环境: 准备测试用的 Swagger 文档
3. 设置开发环境: 安装依赖，配置 IDE
