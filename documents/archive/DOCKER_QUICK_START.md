# Docker 快速启动指南

## ⚠️ 重要提示

**Docker 环境必须使用 `host.docker.internal`，不能使用 `localhost`！**

在 Docker 容器中，`localhost` 指向容器自身，**不是宿主机**。如果 Swagger 服务在宿主机上运行，必须使用 `host.docker.internal` 才能访问。

**⚠️ 关键**: Docker Compose 会读取 `.env` 文件并注入到容器环境变量中。即使 `docker-compose.yml` 中有默认值，`.env` 文件中的配置会**覆盖**默认值。**必须修改 `.env` 文件**！

## 快速开始

### 1. 创建 `.env` 文件

**⚠️ 关键配置**：必须使用 `host.docker.internal`，不要使用 `localhost`！

**步骤**:
1. 复制示例文件：
   ```bash
   # Windows
   Copy-Item .env.example .env
   
   # Linux/Mac
   cp .env.example .env
   ```

2. **编辑 `.env` 文件**，确保使用 `host.docker.internal`：

```env
# API 配置（Docker 环境必须使用 host.docker.internal）
API_BASE_URL=http://host.docker.internal:8081
SWAGGER_BASE_URL=http://host.docker.internal:8081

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

### 2. 启动服务

**Windows (PowerShell):**
```powershell
.\docker-start.ps1
```

**Linux/Mac:**
```bash
chmod +x docker-start.sh
./docker-start.sh
```

**或手动启动:**
```bash
docker-compose up -d
```

### 3. 验证服务

```bash
# 查看容器状态
docker-compose ps

# 查看日志
docker-compose logs -f api-gateway-mcp

# 测试 MCP 服务器
curl http://localhost:8000/

# 访问管理界面
# http://localhost:8501
```

## 常见问题

### 问题 1: 连接失败 - 无法访问 Swagger 服务

**错误信息**: `连接失败` 或 `Connection refused`

**原因**: `.env` 文件中使用了 `localhost` 而不是 `host.docker.internal`

**⚠️ 重要**: Docker Compose 会读取 `.env` 文件并注入到容器环境变量中。即使 `docker-compose.yml` 中有默认值，`.env` 文件中的配置会覆盖默认值！

**解决方案**:
1. **检查 `.env` 文件**中的配置：
   ```bash
   # 查看当前配置
   cat .env | grep SWAGGER_BASE_URL
   ```

2. **修改 `.env` 文件**，将 `localhost` 改为 `host.docker.internal`:
   ```env
   # 修改前（错误）
   SWAGGER_BASE_URL=http://localhost:8081
   API_BASE_URL=http://localhost:8081
   
   # 修改后（正确）
   SWAGGER_BASE_URL=http://host.docker.internal:8081
   API_BASE_URL=http://host.docker.internal:8081
   ```

3. **重启容器**使配置生效:
   ```bash
   docker-compose restart api-gateway-mcp
   ```

4. **验证配置**:
   ```bash
   # 查看容器环境变量
   docker-compose exec api-gateway-mcp env | grep SWAGGER_BASE_URL
   # 应该显示: SWAGGER_BASE_URL=http://host.docker.internal:8081
   ```

### 问题 2: 如何确认 Swagger 服务在宿主机上？

**检查方法**:
1. 在宿主机上访问: `http://localhost:8081/swagger-resources`
2. 如果能够访问，说明服务在宿主机上
3. 在 Docker 容器中必须使用 `host.docker.internal:8081`

### 问题 3: 如何验证网络配置是否正确？

**在容器内测试**:
```bash
# 进入容器
docker-compose exec api-gateway-mcp bash

# 测试连接（应该成功）
curl http://host.docker.internal:8081/swagger-resources

# 测试 localhost（应该失败）
curl http://localhost:8081/swagger-resources
```

## 配置对比

| 场景 | 配置 | 说明 |
|------|------|------|
| **本地开发** | `http://localhost:8081` | 本地环境，直接使用 localhost |
| **Docker 环境** | `http://host.docker.internal:8081` | 容器访问宿主机服务 |
| **远程服务器** | `http://192.168.1.100:8081` | 使用服务器 IP 地址 |

## 相关文档

- [Docker 部署指南](DOCKER_DEPLOYMENT.md) - 完整部署说明
- [Docker 网络配置](DOCKER_NETWORK_CONFIG.md) - 网络配置详细说明
- [邮件通知配置](EMAIL_CONFIGURATION.md) - 邮件配置说明
