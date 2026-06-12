# OpenAPI-MCP-Gateway

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)

> 为 LLM (Claude/Cursor) 提供标准化的 API 网关，智能解析 Swagger/OpenAPI 文档，并安全调用内部业务 API。

## ✨ 特性

- 🚀 **MCP 服务** - 通过 Model Context Protocol 为 LLM 提供 API 访问能力
- 🔍 **智能服务发现** - 自动发现后端 API 模块，定时同步更新
- 📊 **变更检测** - 自动检测接口变更（新增/删除/修改），支持参数和响应 schema 检测
- 📧 **变更通知** - 支持邮件和飞书 Webhook 通知，及时提醒开发者
- 🎛️ **管理面板** - Streamlit Web 界面，可视化管理和配置
- 🐳 **Docker 支持** - 一键部署，支持本地开发和远程服务器部署
- 📝 **Swagger 2.0** - 完整支持 Swagger 2.0 格式解析

## 🚀 快速开始

### 前置要求

- Python 3.11+
- Docker & Docker Compose (可选，用于容器化部署)

### 安装

> **GitHub 克隆后首次设置提示**  
> 1. 务必执行 `cp .env.example .env`（或 Windows Copy-Item）并编辑 `.env`  
> 2. 不要提交 `.env` 或 `data/*.db` 到 Git（已在 `.gitignore` 中忽略）  
> 3. 文档服务端口需与实际 Swagger 服务端口一致（docker-compose 默认示例为 8080）

#### 方式一：本地开发（推荐）

**Windows:**

```powershell
# 1. 克隆项目
git clone <repository-url>
cd api_gateway_mcp

# 2. 设置虚拟环境
.\setup_venv.ps1

# 3. 配置环境变量（关键步骤）
Copy-Item .env.example .env
# 编辑 .env 文件，设置 API_BASE_URL / SWAGGER_BASE_URL 为你的后端服务地址和端口

# 4. （可选）运行测试验证环境
.\tests\run_tests.ps1

# 5. 运行应用
python -m app.main
```

**Linux/Mac:**

```bash
# 1. 克隆项目
git clone <repository-url>
cd api_gateway_mcp

# 2. 设置虚拟环境
chmod +x setup_venv.sh
./setup_venv.sh

# 3. 配置环境变量（关键步骤）
cp .env.example .env
# 编辑 .env 文件，设置 API_BASE_URL / SWAGGER_BASE_URL 为你的后端服务地址和端口

# 4. （可选）运行测试验证环境
./tests/run_tests.sh

# 5. 运行应用
python -m app.main
```

#### 方式二：Docker 部署（推荐）

```bash
# 1. 克隆项目
git clone <repository-url>
cd api_gateway_mcp

# 2. 配置环境变量（关键步骤）
cp .env.example .env
# 编辑 .env 文件，Docker 环境必须使用 host.docker.internal
# 端口需匹配实际 Swagger 服务端口（docker-compose 默认 8080）

# 3. 启动服务
# Windows
.\docker-start.ps1

# Linux/Mac
chmod +x docker-start.sh
./docker-start.sh

# 4. 访问管理界面
# http://localhost:8501
```

## 📖 使用指南（核心用法）

### 1. MCP 配置（Cursor 示例）

#### 方式一：SSE / HTTP 模式（推荐，Docker 部署后使用）

在 Cursor 的 `settings.json` 中添加远程服务地址：

```json
{
  "mcpServers": {
    "openapi-gateway": {
      "url": "http://localhost:8000/sse"
    }
  }
}
```

#### 方式二：本地 Stdio 模式（开发调试用）

```json
{
  "mcpServers": {
    "openapi-gateway": {
      "command": "python",
      "args": ["-m", "app.main"],
      "env": { "PYTHONPATH": "/path/to/api_gateway_mcp" },
      "cwd": "/path/to/api_gateway_mcp"
    }
  }
}
```

启动后，Cursor 即可通过 MCP 资源和工具调用后端 API。

### 2. 三级查询流程（必须严格遵守）

**严禁直接猜测参数**，必须按以下顺序操作：

1. **获取模块列表**  
   资源：`mcp://gateway/modules`  
   返回示例：`["User", "Order", "Payment"]`

2. **获取模块下的 API 列表**  
   资源：`mcp://gateway/docs/{module}`  
   返回该模块下所有接口的 path、method、summary。

3. **获取 API 详细定义**  
   资源：`mcp://gateway/api/{module}/{path}/{method}`  
   返回完整的 JSON Schema 参数定义（含必填项、类型、描述）。

4. **调用 API**  
   工具：`call_api`  
   按第 3 步拿到的 schema 构建参数后调用。

**示例提示词**：
```
我想获取用户信息，请先列出可用模块，再找到 User 模块下的接口，查看获取用户详情的完整参数定义，最后帮我调用该接口。
```

系统会自动按上述四步执行，LLM 可根据返回的 schema 自我修正参数。

### 3. 管理界面

- 访问 `http://localhost:8501`
- 可视化查看模块、接口、变更日志
- 配置通知（邮件 / 飞书 Webhook）
- 手动触发服务发现与变更检测

详细部署与配置见 `documents/` 目录下的对应文档。

## 📁 项目结构

```
api_gateway_mcp/
├── app/                    # 应用代码
│   ├── main.py            # 入口文件
│   ├── infrastructure/     # 基础设施层
│   ├── domain/            # 领域层
│   ├── application/       # 应用层
│   └── interfaces/        # 接口层
│       ├── mcp/          # MCP 接口
│       └── admin_ui/     # 管理界面
├── data/                  # 数据目录
├── documents/            # 文档目录
├── tests/                # 测试文件
│   ├── run_tests.ps1     # Windows 测试脚本
│   ├── run_tests.sh      # Linux/Mac 测试脚本
│   ├── RUN_TESTS.md      # 测试运行指南
│   ├── integration/      # 集成测试
│   └── unit/             # 单元测试
├── requirements.txt      # Python 依赖
├── docker-compose.yml    # Docker Compose 配置
├── setup_venv.ps1       # Windows 环境设置脚本
└── setup_venv.sh        # Linux/Mac 环境设置脚本
```

## 🧪 运行测试

```powershell
# Windows
.\tests\run_tests.ps1

# Linux/Mac
./tests/run_tests.sh
```

详细说明请查看：[测试运行指南](tests/RUN_TESTS.md)

## 📚 文档

- [需求文档](documents/REQUIREMENTS.md) - 项目需求说明
- [架构文档](documents/ARCHITECTURE.md) - 系统架构设计
- [本地开发指南](documents/LOCAL_DEVELOPMENT.md) - 本地开发环境设置
- [Docker 部署指南](documents/DOCKER.md) - Docker 部署完整指南
- [MCP 配置指南](documents/MCP_CONFIGURATION.md) - MCP 服务器配置说明
- [邮件配置指南](documents/EMAIL_CONFIGURATION.md) - 邮件通知配置

## 🛠️ 技术栈

- **语言**: Python 3.11+
- **MCP 框架**: fastmcp
- **HTTP 客户端**: httpx
- **Swagger 解析**: prance
- **数据库**: SQLite
- **Web 框架**: Streamlit
- **变更检测**: deepdiff
- **通知**: smtplib (Email), httpx (飞书 Webhook)

## 🔧 配置说明

### 环境变量

主要配置项（`.env` 文件）：

```env
# API 配置（示例，端口需与实际 Swagger 服务一致）
API_BASE_URL=http://localhost:8080
SWAGGER_BASE_URL=http://localhost:8080

# MCP 服务器配置（SSE 模式）
MCP_HOST=0.0.0.0
MCP_PORT=8000

# 定时任务配置
SERVICE_DISCOVERY_INTERVAL_MINUTES=15
CHANGE_DETECTION_INTERVAL_MINUTES=15

# 邮件通知配置（可选）
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USER=your_email@example.com
SMTP_PASSWORD=your_password
SMTP_FROM=noreply@example.com
```

完整配置说明请查看 `.env.example` 文件。

## 🤝 贡献

欢迎提交 Issue 和 Pull Request！

## 📄 许可证

本项目采用 [MIT 许可证](LICENSE)。
