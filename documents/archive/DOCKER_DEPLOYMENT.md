# Docker 部署指南

## 概述

本项目支持 Docker 容器化部署，包含两个服务：
1. **api-gateway-mcp**: MCP 服务器和定时任务
2. **admin-ui**: Streamlit 管理界面（可选）

## ⚠️ 重要提示

**Docker 环境必须使用 `host.docker.internal`，不能使用 `localhost`！**

在 Docker 容器中，`localhost` 指向容器自身，**不是宿主机**。如果 Swagger 服务在宿主机上运行，必须使用 `host.docker.internal` 才能访问。

**快速参考**: 查看 [Docker 快速启动指南](DOCKER_QUICK_START.md)

## 快速开始

### 1. 准备配置文件

创建 `.env` 文件：

```env
# API 配置
# ⚠️ 重要：Docker 环境中必须使用 host.docker.internal，不能使用 localhost！
# localhost 在容器内指向容器自身，不是宿主机
API_BASE_URL=http://host.docker.internal:8080
SWAGGER_BASE_URL=http://host.docker.internal:8080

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

**⚠️ 重要提示**:
- **Docker 环境必须使用 `host.docker.internal`**，不能使用 `localhost`
- `localhost` 在容器内指向容器自身，无法访问宿主机服务
- 如果 Swagger 服务在宿主机上，必须使用 `http://host.docker.internal:8080`

**详细配置说明**: 
- [Docker 网络配置](DOCKER_NETWORK_CONFIG.md) - 网络配置详细说明
- [邮件通知配置指南](EMAIL_CONFIGURATION.md) - 邮件配置说明
```

### 2. 构建和启动

```bash
# 构建镜像
docker-compose build

# 启动服务
docker-compose up -d

# 查看日志
docker-compose logs -f

# 停止服务
docker-compose down
```

### 3. 访问管理界面

如果启动了 `admin-ui` 服务，访问：

```
http://localhost:8501
```

## 服务说明

### api-gateway-mcp

**功能**:
- MCP 服务器（供 Cursor/Claude 使用）
- 定时任务（服务发现和变更检测）

**端口**: 无（通过 MCP 协议通信）

**数据持久化**: 
- 数据库文件存储在 `./data/api_gateway.db`
- 使用 volume 挂载实现持久化

### admin-ui（可选）

**功能**:
- Streamlit 管理界面
- 模块管理
- 订阅管理
- 定时任务管理

**端口**: 8501

**访问**: http://localhost:8501

## MCP 服务器模式

**重要**: Docker 环境使用 **SSE 模式**（HTTP 服务器），而不是 Stdio 模式。

- **Stdio 模式**: 用于本地开发（Cursor/Claude Desktop），通过管道通信
- **SSE 模式**: 用于 Docker 部署，通过 HTTP 提供服务，端口默认 `8000`

详细说明请查看：[Docker MCP SSE 模式配置](DOCKER_MCP_SSE.md)

## 配置说明

### 环境变量

所有配置项都可以通过环境变量设置：

| 变量名                               | 说明                           | 默认值                  |
| ------------------------------------ | ------------------------------ | ----------------------- |
| `API_BASE_URL`                       | API 目标地址                   | `http://localhost:8080` |
| `SWAGGER_BASE_URL`                   | Swagger 服务基础 URL           | 与 `API_BASE_URL` 相同  |
| `SERVICE_DISCOVERY_INTERVAL_MINUTES` | 服务发现间隔（分钟）           | `15`                    |
| `CHANGE_DETECTION_INTERVAL_MINUTES`  | 变更检测间隔（分钟）           | `15`                    |
| `SMTP_HOST`                          | SMTP 服务器地址                | `localhost`             |
| `SMTP_PORT`                          | SMTP 服务器端口                | `587`                   |
| `SMTP_USER`                          | SMTP 用户名                    | 空                      |
| `SMTP_PASSWORD`                      | SMTP 密码                      | 空                      |
| `SMTP_FROM`                          | 发件人邮箱                     | 空                      |
| `MCP_HOST`                           | MCP 服务器监听地址（SSE 模式） | `0.0.0.0`               |
| `MCP_PORT`                           | MCP 服务器端口（SSE 模式）     | `8000`                  |

### Volume 挂载

- `./data:/app/data`: 数据目录（数据库文件）
- `./.env:/app/.env`: 配置文件（读写模式）

**注意**: `.env` 文件挂载为读写模式，以支持通过管理界面修改配置并持久化保存。如果只需要读取配置，可以改为只读模式（`:ro`），但管理界面的"保存配置"功能将无法使用。

## 网络配置

**重要**: Docker 容器内的 `localhost` 指向容器自身，**不是宿主机**！

### 访问宿主机上的 Swagger 服务

如果 Swagger 服务运行在宿主机上（最常见场景），必须使用 `host.docker.internal`：

```env
SWAGGER_BASE_URL=http://host.docker.internal:8080
API_BASE_URL=http://host.docker.internal:8080
```

`docker-compose.yml` 已配置 `extra_hosts`，支持 `host.docker.internal`。

### 在同一 Docker 网络中

如果后端服务也在 Docker 容器中，可以使用服务名：

```env
SWAGGER_BASE_URL=http://backend-service:8080
```

### 详细说明

查看 [Docker 网络配置说明](DOCKER_NETWORK_CONFIG.md) 获取完整的网络配置指南，包括：
- 不同场景的配置方法
- 网络连接验证方法
- 常见问题排查

## 生产环境建议

### 1. 数据备份

定期备份 `data/` 目录：

```bash
# 备份数据库
docker cp api-gateway-mcp:/app/data/api_gateway.db ./backup/
```

### 2. 日志管理

使用 Docker 日志驱动：

```yaml
logging:
  driver: "json-file"
  options:
    max-size: "10m"
    max-file: "3"
```

### 3. 资源限制

设置资源限制：

```yaml
deploy:
  resources:
    limits:
      cpus: '1'
      memory: 512M
    reservations:
      cpus: '0.5'
      memory: 256M
```

### 4. 健康检查

添加健康检查：

```yaml
healthcheck:
  test: ["CMD", "python", "-c", "import app; print('OK')"]
  interval: 30s
  timeout: 10s
  retries: 3
```

## 故障排除

### 问题 1: 容器无法启动

**检查**:
1. 查看日志: `docker-compose logs api-gateway-mcp`
2. 检查配置文件: `.env` 文件是否存在且格式正确
3. 检查端口: 确保端口未被占用

### 问题 2: 无法访问后端服务

**解决方案**:
1. 检查网络配置
2. 使用 `host.docker.internal` 访问宿主机服务
3. 检查防火墙设置

### 问题 3: 数据库文件权限问题

**解决方案**:
```bash
# 修复权限
sudo chown -R $USER:$USER ./data
```

## 开发模式

### 使用 Docker Compose 开发

```bash
# 启动服务（前台运行，查看日志）
docker-compose up

# 在另一个终端执行命令
docker-compose exec api-gateway-mcp python -m pytest tests/
```

### 挂载代码目录（开发）

修改 `docker-compose.yml`:

```yaml
volumes:
  - ./app:/app/app:ro  # 挂载代码目录（只读）
  - ./data:/app/data
```

## 更新部署

```bash
# 拉取最新代码
git pull

# 重新构建镜像
docker-compose build

# 重启服务
docker-compose up -d
```

## 相关文档

- [Dockerfile](Dockerfile) - 镜像构建文件
- [docker-compose.yml](docker-compose.yml) - 服务编排配置
- [环境变量配置](.env.example) - 配置示例
