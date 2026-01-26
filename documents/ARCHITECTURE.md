# OpenAPI-MCP-Gateway 架构文档

## 1. 项目概述

### 1.1 项目名称

**OpenAPI-MCP-Gateway (Internal Edition)**

### 1.2 核心目标

为 LLM (Claude/Cursor/Trae) 提供一个标准化的本地网关，使其能够智能阅读 Swagger/OpenAPI 文档，并安全、受控地调用内部业务 API。

### 1.3 适用环境

- **部署环境**: 本地内网单机开发环境
- **用户规模**: 单开发者使用
- **并发量**: 极低（< 5 并发请求）
- **安全要求**: 内网环境，基础安全即可

## 2. 架构设计

### 2.1 架构模式

采用 **端口与适配器 (Ports and Adapters)** 架构，也称为 **六边形架构 (Hexagonal Architecture)**。

#### 2.1.1 架构层次

```
┌─────────────────────────────────────────────────────────┐
│                    Interfaces Layer                      │
│  (接口层 - MCP Server)                                  │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│                   Application Layer                      │
│  (应用层 - Use Cases, Decorators)                       │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│                     Domain Layer                         │
│  (领域层 - Entities, Ports)                            │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│                Infrastructure Layer                      │
│  (基础设施层 - Adapters, Config, Container)             │
└─────────────────────────────────────────────────────────┘
```

#### 2.1.2 设计原则

1. **依赖倒置**: 高层模块不依赖低层模块，都依赖抽象（Ports）
2. **单一职责**: 每个模块只负责一个功能
3. **开闭原则**: 对扩展开放，对修改关闭
4. **接口隔离**: 使用小而专的接口

### 2.2 技术选型

| 模块分类     | 组件           | 选型          | 核心作用                          |
| ------------ | -------------- | ------------- | --------------------------------- |
| **核心框架** | Language       | Python 3.11+  | 基础环境                          |
|              | MCP Framework  | fastmcp       | 提供 MCP 服务，对接 Claude/Cursor |
| **数据处理** | Swagger Parser | prance        | ✨ 解析 Swagger，处理 $ref         |
|              | Diff Engine    | deepdiff      | ✨ 计算 JSON 变更，生成通知内容    |
|              | HTTP Client    | httpx         | 异步请求后端接口                  |
| **管理后台** | Web UI         | streamlit     | ✨ 极速构建 Admin 管理大屏         |
| **基础设施** | Database       | sqlite3       | (标准库) 存储模块、快照、日志     |
|              | Scheduler      | APScheduler   | ✨ 执行每 15 分钟的自动巡检        |
|              | Rate Limit     | aiolimiter    | 限制请求速率，保护后端            |
| **工程化**   | Validation     | pydantic      | 数据校验                          |
|              | Config         | python-dotenv | 环境变量管理                      |
|              | Logging        | loguru        | (可选) 更好的日志体验             |
| **交付**     | Container      | Docker        | 统一运行环境                      |

## 3. 核心功能设计

### 3.1 三级渐进式查询（核心中的核心）

#### 3.1.1 设计目标

避免将全量 Swagger 文档传递给 LLM，防止 Token 爆炸（50+ 接口会消耗 5k-10k Token）。

#### 3.1.2 三级查询接口

**Level 1 - 目录查询 (`api://map`)**:

- 返回: 模块名列表
- 示例: `["User", "Order", "Payment"]`

**Level 2 - 列表查询 (`api://list/{module}`)**:

- 返回: 该模块下的 API 列表
- 包含: path, method, summary
- 示例: `[{"path": "/api/users/{id}", "method": "GET", "summary": "获取用户"}]`

**Level 3 - 详情查询 (`api://detail/{path}`)**:

- 返回: 完整的 JSON Schema 参数定义
- 包含: parameters, request_body_schema, responses

### 3.2 API 调用功能

#### 3.2.1 路径参数替换（关键实现）

**问题**: LLM 传递 `{"id": 123}`，如果使用简单 `replace`，会导致 404。

**正确实现**:

- 使用 `string.Template` 或正则表达式
- 准确匹配 `{variable}` 并替换到路径中
- 剩余参数放入 Query Params 或 Body

**示例**:

```python
# 路径: /api/users/{id}
# 参数: {"id": 123}
# 结果: /api/users/123
```

#### 3.2.2 参数验证策略

**简化策略**（本地开发环境）:

- 不做过度验证，让 LLM 尽可能传参
- 如果参数错误，后端 API 会返回 400 错误
- **关键**: 将 400 错误原样透传给 LLM
- **原理**: LLM 看到错误信息（如 "field 'email' is required"）后，具有自我修正能力

### 3.3 限流设计

#### 3.3.1 限流策略

- **算法**: 令牌桶 (Token Bucket)
- **参数**:
  - `max_rate`: 令牌桶容量（开发环境设置较大值，如 100）
  - `rate_per_second`: 每秒补充速率（开发环境设置较大值，如 50/s）
- **策略**: 排队等待，超时返回错误

#### 3.3.2 实现方式

- 使用 `aiolimiter.AsyncLimiter`
- 通过装饰器应用到 `InvokeApiUseCase`

### 3.4 响应大小限制

#### 3.4.1 设计目标

防止大响应导致 IDE 崩溃或 LLM 上下文溢出。

#### 3.4.2 实现方式

- 硬截断: `str(response_body)[:50000]` (50KB)
- 超过时追加: `"...(truncated, size > 50KB)"`

### 3.5 错误处理

#### 3.5.1 错误信息详细程度

**开发模式**: 返回详细错误信息（包含堆栈）

- ✅ Good: `{"error": "TypeError: string indices must be integers"}`
- 帮助 LLM 自我修正

**生产模式**: 返回简化但包含关键信息的错误

#### 3.5.2 错误分类

- **用户错误**: 参数验证失败等
- **系统错误**: 内部错误、网络错误等

## 4. 模块设计

### 4.1 Interfaces Layer (接口层)

#### 4.1.1 职责

- 定义 MCP 的 Resources 和 Tools
- 处理 MCP 协议消息的收发
- 不包含业务逻辑，仅做消息转换

#### 4.1.2 MCP Resources

- `api://map`: 返回模块名列表（Level 1）
- `api://list/{module}`: 返回模块下的 API 列表（Level 2）
- `api://detail/{path}/{method}`: 返回完整 API 定义（Level 3）

### 4.2 Application Layer (应用层)

#### 4.2.1 职责

- 编排业务流程
- 实现横切关注点（限流、日志、异常处理）

#### 4.2.2 Use Cases

**ListModulesUseCase**:

- 从数据库获取模块列表
- 过滤条件: `is_active=1 AND manual_control=1`（只返回活跃且提供服务的模块）
- 返回模块状态信息（名称、状态、检查时间、是否提供服务）

**GetApiListUseCase**:

- 从本地快照 (`api_snapshots`) 读取接口列表
- 提取 `paths` 里的 keys (path, method, summary)
- 支持 `force_refresh` 参数：如果为 True，则从 HTTP 抓取最新并更新数据库

**GetApiDetailUseCase**:

- 从本地快照 (`api_snapshots`) 读取 API 详细定义
- 使用 Prance 在内存中解析 `$ref` 引用
- 支持指定模块、路径、方法
- 支持 `force_refresh` 参数：如果为 True，则从 HTTP 抓取最新并更新数据库

**RefreshRegistryUseCase**:

- 手动触发服务发现
- 调用 ServiceDiscovery 同步模块列表

**GetFixPromptUseCase**:

- 从 change_logs 获取变更信息
- 生成修复建议 Prompt

#### 4.2.3 后台服务

**MonitorService** (后台定时任务):

- 使用 APScheduler 定时执行（默认 15 分钟）
- 执行服务发现流程:
  1. ServiceDiscovery 访问 `/swagger-resources`
  2. 识别新增/删除的 API Group
  3. DatabaseRepository 同步更新到 `api_modules` 表
- 执行变更检测流程:
  1. 遍历所有活跃模块
  2. HttpApiRepository 获取当前 Swagger (从 URL)
  3. HttpApiRepository 计算 content_hash (MD5)
  4. DatabaseRepository 获取上一次快照的 content_hash
  5. 如果 hash 相同，跳过变更检测（性能优化）
  6. 如果 hash 不同:
     - DatabaseRepository 获取上一次快照的 content_json
     - ChangeDetector 计算 Diff (deepdiff)
     - DatabaseRepository 保存变更日志到 `change_logs`
     - HttpApiRepository 更新快照到 `api_snapshots` (UPSERT)
     - DatabaseRepository 查找订阅者
     - NotificationService 发送通知

#### 4.2.4 Decorators

- `@rate_limit`: 限流装饰器

### 4.3 Domain Layer (领域层)

#### 4.3.1 职责

- 定义业务实体（Entities）
- 定义接口规范（Ports）

#### 4.3.2 Entities

**ApiCatalog**:

- 模块列表

**ApiList**:

- API 列表（path, method, summary）

**ApiDefinition**:

- 完整的 API 定义（parameters, request_body_schema, responses）

#### 4.3.3 Ports

**ApiRepository**:

- `get_api_detail(module: str, path: str, method: str) -> Optional[ApiDefinition]`
- 从 URL 获取 Swagger 并解析

### 4.4 Infrastructure Layer (基础设施层)

#### 4.4.1 职责

- 实现 Ports 定义的具体功能
- 处理外部依赖（文件系统、HTTP 请求）
- 依赖注入和配置管理

#### 4.4.2 Adapters

**HttpApiRepository** (只负责写):

- **职责**: 从 URL 动态获取 Swagger 文档并存入 SQLite
- 访问 `/swagger-resources` 或 `/v2/api-docs?group={module}` 获取 Swagger JSON
- 使用 `prance` 解析 Swagger 2.0
- 特殊处理 `in: body` 参数和 `R«...»` 泛型响应
- 解析所有 `$ref` 引用（包括嵌套引用）
- 将解析后的 JSON 存入 `api_snapshots` 表
- **不直接返回给 MCP**，只负责数据抓取和存储

**DatabaseRepository (SqliteApiRepository)** (只负责读):

- **职责**: 从 SQLite 数据库读取数据并返回给 MCP
- 模块管理（api_modules）: 查询、更新模块列表
- 快照管理（api_snapshots）: 读取 `content_json`，返回给用例
- 变更日志（change_logs）: 查询变更历史
- 订阅管理（module_subscribers）: 查询订阅者列表
- **不负责 HTTP 请求**，只负责数据库操作
- **查询过滤 (Filter Logic)**:- 所有面向 MCP 的查询 (`list_modules`, `get_api_detail`) 必须强制附加条件:
  - `WHERE is_active = 1 AND manual_control = 1`
  - 确保 LLM 永远不会接触到未经人工审核的"垃圾接口"。

**ServiceDiscovery**:

- 定时访问 `/swagger-resources` 接口
- 自动识别新增/删除的 API Group
- 同步更新到数据库

**ChangeDetector**:

- 对比快照和当前 Swagger
- 使用 `deepdiff` 算法识别变更
- 生成变更报告（Diff Report）
- 保存到 change_logs 表

**NotificationService**:

- 策略模式实现不同通知方式
- Email 通知（smtplib）
- 飞书 Webhook 通知（httpx）
- 根据订阅关系发送通知

**HttpxApiExecutor**:

- 使用 `httpx` 发送 HTTP 请求
- 自动注入认证 Token
- 统一异常处理
- 请求超时控制
- 响应大小限制

#### 4.4.3 Container

- 依赖注入容器（单例模式）
- 组装所有组件
- 初始化顺序:
  1. 加载配置
  2. 初始化限流器
  3. 初始化适配器
  4. 初始化用例

## 5. 配置设计

### 5.1 配置项

| 配置项           | 环境变量                | 默认值                  | 说明                             |
| ---------------- | ----------------------- | ----------------------- | -------------------------------- |
| 项目根目录       | `N/A`                   | 自动计算                | 项目根目录路径（只读属性）       |
| API 基础地址     | `API_BASE_URL`          | `http://localhost:8080` | 目标 API 服务地址                |
| API 认证 Token   | `API_AUTH_TOKEN`        | `None`                  | API 认证令牌                     |
| 认证 Header      | `API_AUTH_HEADER`       | `Authorization`         | 认证头名称                       |
| 认证前缀         | `API_AUTH_PREFIX`       | `Bearer`                | Token 前缀                       |
| 限流容量         | `RATE_LIMIT_MAX`        | `100`                   | 令牌桶容量（开发环境大值）       |
| 限流速率         | `RATE_LIMIT_PER_SECOND` | `50.0`                  | 每秒补充速率（开发环境大值）     |
| Swagger 基础地址 | `SWAGGER_BASE_URL`      | `http://localhost:8080` | Swagger 服务地址                 |
| 服务发现间隔     | `DISCOVERY_INTERVAL`    | `900`                   | 定时任务间隔（秒，默认 15 分钟） |
| HTTP 连接超时    | `HTTP_CONNECT_TIMEOUT`  | `10`                    | 连接超时（秒）                   |
| HTTP 读取超时    | `HTTP_READ_TIMEOUT`     | `30`                    | 读取超时（秒）                   |
| 响应大小限制     | `MAX_RESPONSE_SIZE`     | `50000`                 | 最大响应大小（字节）             |
| 日志级别         | `LOG_LEVEL`             | `DEBUG`                 | 日志级别                         |
| 日志格式         | `LOG_FORMAT`            | `text`                  | 日志格式（text/json）            |

**注意**: `project_root` 是只读属性，通过 `settings.project_root` 访问，自动基于 `config.py` 文件位置计算项目根目录，用于定位项目内的资源文件（如 `database/schema.sql`）。

### 5.2 配置加载

- 使用 `python-dotenv` 从 `.env` 文件加载
- 支持环境变量覆盖

## 6. 部署设计

### 6.1 Docker 镜像

- **基础镜像**: `python:3.11-slim`
- **构建步骤**: 安装依赖 → 复制代码 → 设置启动命令

### 6.2 Docker Compose

- 简化配置（开发环境无需健康检查、资源限制）
- 挂载 `data/` 目录和 `.env` 文件

### 6.3 启动流程

1. 加载环境变量配置
2. 初始化 Container（依赖注入）
3. 验证 Swagger 文档存在
4. 启动 FastMCP 服务器（SSE 模式）
5. 等待 MCP 客户端连接

## 7. 数据流设计

### 7.1 服务发现与监控流程

```
定时任务 (APScheduler, 每 15 分钟)
    ↓
MonitorService
    ↓
ServiceDiscovery
    ↓
访问 /swagger-resources (httpx)
    ↓
获取 API Group 列表
    ↓
DatabaseRepository 查询现有模块 (api_modules)
    ↓
对比识别新增/删除的模块
    ↓
DatabaseRepository 更新数据库
    ↓
对每个活跃模块执行变更检测
    ↓
ChangeDetector
    ↓
HttpApiRepository 获取当前 Swagger (从 URL)
    ↓
HttpApiRepository 计算 content_hash (MD5)
    ↓
DatabaseRepository 获取上一次快照的 content_hash
    ↓
如果 hash 相同，跳过变更检测（性能优化）
    ↓
如果 hash 不同:
    ↓
DatabaseRepository 获取上一次快照的 content_json
    ↓
计算 Diff (deepdiff)
    ↓
如果有变更:
    ↓
DatabaseRepository 保存变更日志 (change_logs)
    ↓
DatabaseRepository 更新快照 (UPSERT)
    ↓
DatabaseRepository 查找订阅者 (module_subscribers)
    ↓
NotificationService
    ↓
发送通知 (Email/飞书)
```

### 7.2 MCP 查询流程

#### 7.2.1 Level 1: 查模块目录 (list_modules)

```
LLM Request (list_modules)
    ↓
MCP Server
    ↓
ListModulesUseCase
    ↓
DatabaseRepository (SqliteApiRepository)
    ↓
查询 api_modules 表
    ↓
返回模块列表（从数据库）
```

**说明**:

- 查询 `api_modules` 表
- 过滤条件: `is_active=1 AND manual_control=1`（只返回活跃且提供服务的模块）
- 返回模块列表及其状态信息

#### 7.2.2 Level 2: 查接口列表 (get_api_list)

```
LLM Request (get_api_list, module='core')
    ↓
MCP Server
    ↓
GetApiListUseCase
    ↓
检查 force_refresh 参数
    ↓
┌─────────────────────────────────────┐
│ 默认: 从本地快照读取 (推荐)          │
└─────────────────────────────────────┘
    ↓
DatabaseRepository (SqliteApiRepository)
    ↓
查询 api_snapshots 表 (module_name='core')
    ↓
读取 content_json
    ↓
内存解析 JSON
    ↓
提取 paths 里的 keys (path, method, summary)
    ↓
返回 API 列表

┌─────────────────────────────────────┐
│ 强制刷新: 从 HTTP 抓取最新           │
└─────────────────────────────────────┘
    ↓
HttpApiRepository
    ↓
抓取最新 Swagger (从 URL)
    ↓
更新 api_snapshots 表 (UPSERT)
    ↓
返回 API 列表
```

**说明**:

- **默认行为**: 从本地快照 (`api_snapshots`) 读取，性能更好
- **强制刷新**: 如果 `force_refresh=True`，则从 HTTP 抓取最新并更新数据库

#### 7.2.3 Level 3: 查接口详情 (get_api_detail)

```
LLM Request (get_api_detail, module='core', path='/user/{id}', method='GET')
    ↓
MCP Server
    ↓
GetApiDetailUseCase
    ↓
检查 force_refresh 参数
    ↓
┌─────────────────────────────────────┐
│ 默认: 从本地快照读取 (推荐)          │
└─────────────────────────────────────┘
    ↓
DatabaseRepository (SqliteApiRepository)
    ↓
查询 api_snapshots 表 (module_name='core')
    ↓
读取 content_json
    ↓
Prance Parser (内存解析)
    ↓
解析 $ref 引用（包括嵌套引用）
    ↓
提取指定 path + method 的完整定义
    ↓
剔除冗余字段，返回 Clean Schema
    ↓
返回 ApiDefinition（已解析 $ref）
```

**说明**:

- **核心修正**: 从本地快照读取，而不是实时 HTTP 抓取
- **性能优化**: 避免每次查询都发起 HTTP 请求
- **$ref 解析**: 使用 Prance 在内存中解析所有引用
- **强制刷新**: 如果 `force_refresh=True`，则从 HTTP 抓取最新并更新数据库

### 7.3 管理面板流程

```
用户访问 Streamlit Web UI (app/interfaces/web/admin.py)
    ↓
大盘概览页面
    ↓
DatabaseRepository 查询模块列表 (api_modules)
    ↓
显示表格（名称、状态、检查时间等）
    ↓
用户点击"一键同步"
    ↓
RefreshRegistryUseCase
    ↓
ServiceDiscovery (立即执行)
    ↓
更新数据库
    ↓
刷新页面显示
```

## 8. 安全设计（简化版 - 开发环境）

### 8.1 认证安全

- Token 通过环境变量配置
- 开发模式允许完整日志（便于调试）

### 8.2 输入验证

- 基础验证（类型、必填项）
- 路径参数基础验证
- 依赖后端 API 的验证（将错误透传给 LLM）

### 8.3 日志安全

- 开发模式：详细日志（包含 Token）
- 生产模式：敏感信息脱敏

## 9. 文件目录结构

```
mcp-gateway/
├── app/
│   ├── __init__.py
│   ├── main.py                    # [入口] 启动 FastMCP + Streamlit + 定时任务
│   ├── infrastructure/            # [基础设施层]
│   │   ├── __init__.py
│   │   ├── config.py              # 环境变量配置
│   │   ├── container.py            # 依赖注入容器
│   │   ├── db/                    # 数据库相关
│   │   │   ├── __init__.py
│   │   │   └── schema.sql         # 数据库结构定义（SQL 文件）
│   │   └── adapters/              # 具体实现
│   │       ├── __init__.py
│   │       ├── http_repo.py       # HttpApiRepository (从 URL 获取 Swagger)
│   │       ├── database_repo.py   # DatabaseRepository (SQLite 操作)
│   │       ├── service_discovery.py # ServiceDiscovery (服务发现)
│   │       ├── change_detector.py  # ChangeDetector (变更检测)
│   │       ├── notification_service.py # NotificationService (通知服务)
│   │       └── http_executor.py   # httpx 请求封装
│   ├── domain/                    # [领域层]
│   │   ├── __init__.py
│   │   ├── models/                # 领域模型
│   │   │   ├── __init__.py
│   │   │   ├── catalog.py         # ApiCatalog, ApiList
│   │   │   ├── definition.py      # ApiDefinition, Parameter
│   │   │   └── runtime.py         # ApiResult
│   │   ├── exceptions.py         # 领域异常
│   │   └── ports/                 # 接口定义 (抽象类)
│   │       ├── __init__.py
│   │       ├── api_repository.py
│   │       └── api_executor.py
│   ├── application/               # [应用层]
│   │   ├── __init__.py
│   │   ├── use_cases/             # 业务逻辑（MCP 查询）
│   │   │   ├── __init__.py
│   │   │   ├── list_modules.py    # 列出模块
│   │   │   ├── get_api_detail.py  # 获取 API 详情
│   │   │   ├── refresh_registry.py # 刷新注册表
│   │   │   └── get_fix_prompt.py  # 获取修复 Prompt
│   │   ├── services/              # 后台服务
│   │   │   ├── __init__.py
│   │   │   └── monitor_service.py # MonitorService (定时任务)
│   │   └── decorators/           # 装饰器
│   │       ├── __init__.py
│   │       └── ratelimit.py       # 限流装饰器
│   └── interfaces/               # [接口层]
│       ├── __init__.py
│       ├── mcp/                  # MCP 接口
│       │   ├── __init__.py
│       │   └── server.py          # MCP Tools 定义
│       └── web/                  # Web 管理界面
│           ├── __init__.py
│           └── admin.py          # Streamlit 管理面板
├── database/
│   └── schema.sql                # 数据库结构定义（SQL 文件）
├── documents/                     # 文档目录
│   ├── ARCHITECTURE.md            # 架构文档（本文件）
│   ├── REQUIREMENTS.md            # 需求文档
│   └── ...
├── tests/                         # 测试文件
│   ├── __init__.py
│   ├── unit/
│   ├── integration/
│   │   └── test_http_repo.py     # HttpApiRepository 集成测试
│   └── e2e/
├── .env                           # 配置文件
├── .env.example                   # 配置示例
├── requirements.txt               # Python 依赖
├── Dockerfile                     # 镜像构建
├── docker-compose.yml             # 一键编排
└── README.md                      # 项目说明
```

**关键文件说明**:

- `app/main.py`: 启动入口，同时启动 FastMCP、Streamlit 和定时任务
- `app/interfaces/web/admin.py`: Streamlit 管理面板入口
- `app/application/services/monitor_service.py`: 后台定时任务服务
- `app/infrastructure/db/schema.sql`: 数据库结构定义（SQL 文件）
- `database/schema.sql`: 数据库结构定义（SQL 文件，用于初始化）

## 11. 关键实现要点

### 11.1 服务发现（核心功能）

- 定时访问 `/swagger-resources` 获取 API Group 列表
- 自动识别新增/删除的模块
- 同步更新到数据库

### 11.2 Swagger 解析（核心功能）

- 使用 `prance` 解析 Swagger 2.0
- 特殊处理 `in: body` 参数
- 特殊处理 `R«...»` 泛型响应（仅提示存在，不提供服务）
- 解析所有 `$ref` 引用（包括嵌套引用）

### 11.3 变更检测（核心功能）

- 使用 `deepdiff` 计算 JSON 变更
- 每个模块只保留最新快照（UNIQUE 约束）
- 变更日志只存储 Diff Report，不存储完整 JSON
- 使用 MD5 指纹快速判断是否有变更

### 11.4 通知服务（核心功能）

- 策略模式实现不同通知方式
- Email 通知（smtplib）
- 飞书 Webhook 通知（httpx）
- 支持一人多订阅

### 11.5 数据库设计

- SQLite 本地数据库
- 快照表使用 UNIQUE 约束，每个模块只保留一行
- 变更日志只存储文本格式的 Diff Report，节省空间

### 11.6 定时任务

- 使用 APScheduler 执行定时任务
- 默认间隔 15 分钟
- 执行服务发现和变更检测


   