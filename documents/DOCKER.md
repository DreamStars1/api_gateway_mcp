# Docker 部署指南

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
# API 配置（Docker 环境必须使用 host.docker.internal，端口需匹配实际服务）
API_BASE_URL=http://host.docker.internal:8080
SWAGGER_BASE_URL=http://host.docker.internal:8080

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

## 服务说明

### api-gateway-mcp

**功能**:
- MCP 服务器（SSE 模式，HTTP 服务）
- 定时任务（服务发现和变更检测）

**端口**: 8000（可通过 `MCP_PORT` 环境变量配置）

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

MCP 服务器有两种运行模式：

1. **Stdio 模式**（标准输入输出）
   - 用于本地开发，如 Claude Desktop、Cursor
   - 通过管道直接通信，无法通过网络访问
   - 启动方式：`python -m app.main`

2. **SSE 模式**（Server-Sent Events，HTTP 服务器）
   - 用于 Docker 部署和团队协作
   - 通过 HTTP 协议提供服务，可以被外部访问
   - 启动方式：`python -m app.main --sse`
   - **Docker 环境默认使用此模式**

### SSE 模式配置

`Dockerfile` 已配置以 SSE 模式启动：

```dockerfile
CMD ["python", "-m", "app.main", "--sse"]
```

`docker-compose.yml` 已配置端口暴露：

```yaml
ports:
  - "${MCP_PORT:-8000}:8000"
```

### 访问方式

**本地访问**:
```
http://localhost:8000
```

**远程访问**:
```
http://<服务器IP>:8000
```

**重要提示**：服务器已配置 `allowed_hosts=["*"]`，允许通过 IP 地址访问，不会出现 421 Misdirected Request 错误。

## 网络配置

### 问题说明

Docker 容器默认使用独立的网络命名空间，容器内的 `localhost` 指向容器自身，**不是宿主机**。

如果 Swagger 服务运行在宿主机上（例如 `http://localhost:8080`），容器内使用 `localhost` 无法访问到宿主机的服务。

### 解决方案

#### 方案一：使用 `host.docker.internal`（推荐）

`host.docker.internal` 是 Docker 提供的特殊主机名，用于从容器内访问宿主机服务。

**配置 docker-compose.yml**:

`docker-compose.yml` 已配置 `extra_hosts`，支持 `host.docker.internal`：

```yaml
extra_hosts:
  - "host.docker.internal:host-gateway"
```

**配置 .env 文件**:

在 `.env` 文件中使用 `host.docker.internal`：

```env
# 如果 Swagger 服务在宿主机上
SWAGGER_BASE_URL=http://host.docker.internal:8080
API_BASE_URL=http://host.docker.internal:8080
```

**验证配置**:

```bash
# 进入容器
docker-compose exec api-gateway-mcp bash

# 测试连接（应该成功）
curl http://host.docker.internal:8080/swagger-resources

# 测试 localhost（应该失败）
curl http://localhost:8080/swagger-resources
```

#### 方案二：使用宿主机 IP 地址

如果 `host.docker.internal` 不可用（某些 Linux 系统），可以使用宿主机的实际 IP 地址。

**获取宿主机 IP**:

**Windows:**
```powershell
ipconfig
# 查找 IPv4 地址，例如：192.168.1.100
```

**Linux/Mac:**
```bash
hostname -I | awk '{print $1}'
```

**配置 .env 文件**:

```env
# 使用宿主机 IP（替换为实际 IP）
SWAGGER_BASE_URL=http://192.168.1.100:8080
API_BASE_URL=http://192.168.1.100:8080
```

#### 方案三：使用 Docker 网络（如果后端也在 Docker 中）

如果 Swagger 服务也在 Docker 容器中运行，可以使用 Docker 服务名：

```env
# 如果后端服务名为 backend-service
SWAGGER_BASE_URL=http://backend-service:8080
API_BASE_URL=http://backend-service:8080
```

### 配置示例

| 场景 | 配置 | 说明 |
|------|------|------|
| **本地开发** | `http://localhost:8081` | 本地环境，直接使用 localhost |
| **Docker 环境（宿主机服务）** | `http://host.docker.internal:8081` | ⚠️ **必须使用**，不能使用 localhost |
| **Docker 环境（容器服务）** | `http://backend-service:8080` | 使用 Docker 服务名 |
| **远程服务器** | `http://192.168.1.100:8081` | 使用服务器 IP 地址 |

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

**注意**: `.env` 文件挂载为读写模式，以支持通过管理界面修改配置并持久化保存。

## 常见问题

### 问题 1: 连接失败 - 无法访问 Swagger 服务

**错误信息**: `连接失败` 或 `Connection refused`

**原因**: `.env` 文件中使用了 `localhost` 而不是 `host.docker.internal`

**解决方案**:
1. **检查 `.env` 文件**中的配置：
   ```bash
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

### 问题 2: MCP 服务器端口被占用

**错误信息**: `Address already in use`

**解决方案**:
1. 修改 `.env` 文件中的 `MCP_PORT` 为其他端口
2. 或停止占用端口的其他服务

### 问题 3: 无法从外部访问 MCP 服务器

**症状**: 容器内可以访问，但外部无法访问

**解决方案**:
1. 检查 `docker-compose.yml` 中的 `ports` 配置
2. 确认 `MCP_HOST` 设置为 `0.0.0.0`（不是 `localhost` 或 `127.0.0.1`）
3. 检查防火墙设置

### 问题 4: 421 Misdirected Request 错误

**原因**：客户端使用 IP 地址（如 `192.168.124.12:8000`）访问，但服务器校验 Host header 失败。

**解决方案**：服务器已配置 `allowed_hosts=["*"]`，允许所有 Host header。如果仍然出现此错误，请检查：
- 客户端是否正确使用 GET 方法请求 `/sse` 端点（不是 POST）
- 网络连接是否正常
- 防火墙是否开放了 8000 端口

### 问题 5: 数据库文件权限问题

**解决方案**:
```bash
# 修复权限
sudo chown -R $USER:$USER ./data
```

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

- [MCP 配置指南](MCP_CONFIGURATION.md) - MCP 客户端配置
- [邮件通知配置](EMAIL_CONFIGURATION.md) - 邮件配置说明
- [本地开发指南](LOCAL_DEVELOPMENT.md) - 本地开发环境设置
