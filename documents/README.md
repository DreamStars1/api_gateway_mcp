# 文档目录

本目录包含项目的核心文档。

## 📚 用户文档

### 快速开始
- **[Docker 部署指南](DOCKER.md)** - Docker 环境完整部署指南（包含快速启动、网络配置、SSE 模式等）
- **[MCP 配置指南](MCP_CONFIGURATION.md)** - MCP 服务器配置（本地开发 + 远程部署）
- **[本地开发指南](LOCAL_DEVELOPMENT.md)** - 本地开发环境设置

### 配置文档
- **[邮件通知配置](EMAIL_CONFIGURATION.md)** - 邮件服务配置说明
- **[调度器集成](SCHEDULER_INTEGRATION.md)** - 定时任务调度器说明

## 📖 技术文档

### 架构与设计
- **[架构文档](ARCHITECTURE.md)** - 系统架构设计（最新版，推荐阅读）
- **[需求文档](REQUIREMENTS.md)** - 项目需求说明
- **[代码规范](CODING_STANDARDS.md)** - 代码规范文档（包含 Google Style 文档字符串规范）

## 📦 归档文档

历史开发文档已移至 `archive/` 目录：
- `DEVELOPMENT_PLAN.md` - 开发计划（历史）
- `DEVELOPMENT_PROGRESS.md` - 开发进度（历史）
- `DOCKER_QUICK_START.md` - 已合并到 DOCKER.md
- `DOCKER_DEPLOYMENT.md` - 已合并到 DOCKER.md
- `DOCKER_NETWORK_CONFIG.md` - 已合并到 DOCKER.md
- `DOCKER_MCP_SSE.md` - 已合并到 DOCKER.md
- `MCP_REMOTE_SSE_CONFIG.md` - 已合并到 MCP_CONFIGURATION.md
- `MCP_DEMO_PROMPT.md` - 已合并到 MCP_CONFIGURATION.md

## 🚀 快速导航

### 新用户
1. **开始使用**: 阅读 [Docker 部署指南](DOCKER.md) 或 [本地开发指南](LOCAL_DEVELOPMENT.md)
2. **配置 MCP**: 阅读 [MCP 配置指南](MCP_CONFIGURATION.md)
3. **了解架构**: 阅读 [架构文档](ARCHITECTURE.md)

### 开发者
1. **代码规范**: 阅读 [代码规范](CODING_STANDARDS.md)（必读）
2. **本地开发**: 阅读 [本地开发指南](LOCAL_DEVELOPMENT.md)
3. **架构设计**: 阅读 [架构文档](ARCHITECTURE.md)

### 运维人员
1. **Docker 部署**: 阅读 [Docker 部署指南](DOCKER.md)
2. **邮件配置**: 阅读 [邮件通知配置](EMAIL_CONFIGURATION.md)
3. **调度器配置**: 阅读 [调度器集成](SCHEDULER_INTEGRATION.md)

## 📝 文档说明

### DOCKER.md
完整的 Docker 部署指南，包含：
- 快速启动步骤
- 网络配置说明（host.docker.internal）
- SSE 模式配置
- 常见问题排查
- 生产环境建议

### MCP_CONFIGURATION.md
MCP 服务器配置指南，包含：
- 本地开发配置（Stdio 模式）
- 远程服务器配置（SSE 模式）
- 客户端配置（Cursor/Claude Desktop）
- 安全配置（HTTPS、认证）
- 测试场景和验证要点

### ARCHITECTURE.md
系统架构设计文档，包含：
- 精简的架构设计
- 核心功能设计（三级查询、路径参数替换、参数验证等）
- 最终技术栈确认
- 关键实现要点
- 完整的模块设计和数据流设计

### CODING_STANDARDS.md
代码规范文档，包含：
- Google Style 文档字符串规范
- 类型提示要求
- 命名规范
- 异常处理规范
- 代码组织规范
- 代码检查工具配置
