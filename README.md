# OpenAPI-MCP-Gateway (Internal Edition)

为 LLM (Claude/Cursor/Trae) 提供一个标准化的本地网关，使其能够智能阅读 Swagger/OpenAPI 文档，并安全、受控地调用内部业务 API。

## 项目结构

```
mcp-gateway/
├── app/                    # 应用代码
│   ├── main.py            # 入口文件
│   ├── infrastructure/   # 基础设施层
│   ├── domain/           # 领域层
│   ├── application/      # 应用层
│   └── interfaces/       # 接口层
├── data/                  # Swagger 文档目录
├── documents/            # 文档目录
├── tests/                # 测试文件
├── .env                  # 配置文件
├── requirements.txt      # Python 依赖
├── Dockerfile           # Docker 镜像
├── docker-compose.yml    # Docker Compose 配置
├── setup_venv.ps1        # Windows 虚拟环境设置脚本
└── setup_venv.sh         # Linux/Mac 虚拟环境设置脚本
```

## 快速开始

### 方式一：本地虚拟环境（推荐开发使用）

#### Windows (PowerShell)

```powershell
# 1. 设置虚拟环境（自动创建、激活、安装依赖）
.\setup_venv.ps1

# 2. 手动激活虚拟环境（如果脚本已结束）
.\venv\Scripts\Activate.ps1

# 3. 复制配置文件
Copy-Item .env.example .env
# 编辑 .env 文件，配置你的 API 地址和 Token

# 4. 准备 Swagger 文档
# 将你的 Swagger/OpenAPI JSON 文件放入 data/api_docs.json

# 5. 运行应用
python -m app.main
```

#### Linux/Mac

```bash
# 1. 设置虚拟环境（自动创建、激活、安装依赖）
chmod +x setup_venv.sh
./setup_venv.sh

# 2. 手动激活虚拟环境（如果脚本已结束）
source venv/bin/activate

# 3. 复制配置文件
cp .env.example .env
# 编辑 .env 文件，配置你的 API 地址和 Token

# 4. 准备 Swagger 文档
# 将你的 Swagger/OpenAPI JSON 文件放入 data/api_docs.json

# 5. 运行应用
python -m app.main
```

#### 手动设置（如果脚本不可用）

```bash
# 1. 创建虚拟环境
python -m venv venv  # 或 python3 -m venv venv

# 2. 激活虚拟环境
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

# 3. 安装依赖
pip install -r requirements.txt

# 4. 配置环境变量
cp .env.example .env
# 编辑 .env 文件

# 5. 运行应用
python -m app.main
```

### 方式二：Docker 容器（推荐生产使用）

```bash
# 1. 复制配置文件
cp .env.example .env
# 编辑 .env 文件

# 2. 准备 Swagger 文档
# 将你的 Swagger/OpenAPI JSON 文件放入 data/api_docs.json

# 3. 启动服务
docker-compose up
```

## 环境要求

- Python 3.11+
- 虚拟环境（venv）或 Docker
- Swagger/OpenAPI 3.0 JSON 文档

## 配置说明

详细配置项请参考 `.env.example` 文件，主要配置包括：

- `API_BASE_URL`: 目标 API 服务地址
- `API_AUTH_TOKEN`: API 认证令牌
- `SWAGGER_DOC_PATH`: Swagger 文档路径
- `RATE_LIMIT_MAX`: 限流容量（开发环境建议 100）
- `RATE_LIMIT_PER_SECOND`: 限流速率（开发环境建议 50.0）

## 开发文档

- **架构文档**: `documents/ARCHITECTURE.md`
- **开发计划**: `documents/DEVELOPMENT_PLAN.md`
- **任务清单**: `TODO.md`
- **阶段完成文档**: `documents/PHASE_*_COMPLETED.md`

## 故障排除

### PowerShell 执行策略错误

如果遇到 "无法加载文件，因为在此系统上禁止运行脚本" 错误：

```powershell
# 以管理员身份运行 PowerShell，执行：
Set-ExecutionPolicy RemoteSigned -Scope CurrentUser
```

### 虚拟环境激活失败

确保使用正确的激活脚本：
- Windows: `venv\Scripts\Activate.ps1` 或 `venv\Scripts\activate.bat`
- Linux/Mac: `source venv/bin/activate`

### 依赖安装失败

```bash
# 升级 pip
pip install --upgrade pip

# 重新安装依赖
pip install -r requirements.txt
```
