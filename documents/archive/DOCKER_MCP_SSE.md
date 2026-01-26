# Docker 环境 MCP SSE 模式配置

## 问题说明

MCP 服务器有两种运行模式：

1. **Stdio 模式**（标准输入输出）
   - 用于本地开发，如 Claude Desktop、Cursor
   - 通过管道直接通信，无法通过网络访问
   - 启动方式：`python -m app.main`

2. **SSE 模式**（Server-Sent Events，HTTP 服务器）
   - 用于 Docker 部署和团队协作
   - 通过 HTTP 协议提供服务，可以被外部访问
   - 启动方式：`python -m app.main --sse`

## Docker 配置

### 1. 端口暴露

`docker-compose.yml` 已配置端口暴露：

```yaml
ports:
  - "${MCP_PORT:-8000}:8000"
```

默认端口为 `8000`，可通过环境变量 `MCP_PORT` 自定义。

### 2. SSE 模式启动

`Dockerfile` 已配置以 SSE 模式启动：

```dockerfile
CMD ["python", "-m", "app.main", "--sse"]
```

### 3. 环境变量配置

在 `.env` 文件中可以配置 MCP 服务器：

```env
# MCP 服务器配置（SSE 模式）
MCP_HOST=0.0.0.0
MCP_PORT=8000
```

## 访问方式

### 本地访问

启动容器后，可以通过以下地址访问：

```
http://localhost:8000
```

### 远程访问

如果部署在服务器上，可以通过服务器 IP 访问：

```
http://<服务器IP>:8000
```

**重要提示**：服务器已配置 `allowed_hosts=["*"]`，允许通过 IP 地址访问，不会出现 421 Misdirected Request 错误。

### 常见问题

#### 1. 421 Misdirected Request 错误

**原因**：客户端使用 IP 地址（如 `192.168.124.12:8000`）访问，但服务器校验 Host header 失败。

**解决方案**：服务器已配置 `allowed_hosts=["*"]`，允许所有 Host header。如果仍然出现此错误，请检查：
- 客户端是否正确使用 GET 方法请求 `/sse` 端点（不是 POST）
- 网络连接是否正常
- 防火墙是否开放了 8000 端口

#### 2. 405 Method Not Allowed 错误

**原因**：客户端使用 POST 方法请求 `/sse` 端点，但该端点只接受 GET 请求。

**解决方案**：确保客户端使用 GET 方法建立 SSE 连接。

#### 3. 404 Not Found - OAuth 路径

**原因**：某些客户端会尝试访问 `/.well-known/oauth-authorization-server` 路径，但服务器未实现 OAuth 功能。

**解决方案**：这是可选的，不影响 MCP 功能，可以忽略。

### 健康检查

访问根路径可以检查服务是否正常运行：

```bash
curl http://localhost:8000/
```

## 配置示例

### .env 文件

```env
# API 配置
API_BASE_URL=http://host.docker.internal:8080
SWAGGER_BASE_URL=http://host.docker.internal:8080

# MCP 服务器配置（SSE 模式）
MCP_HOST=0.0.0.0
MCP_PORT=8000

# 定时任务配置
SERVICE_DISCOVERY_INTERVAL_MINUTES=15
CHANGE_DETECTION_INTERVAL_MINUTES=15
```

### docker-compose.yml

```yaml
services:
  api-gateway-mcp:
    ports:
      - "${MCP_PORT:-8000}:8000"
    environment:
      - MCP_PORT=${MCP_PORT:-8000}
      - MCP_HOST=${MCP_HOST:-0.0.0.0}
```

## 验证配置

### 1. 检查容器是否启动

```bash
docker-compose ps
```

应该看到 `api-gateway-mcp` 服务状态为 `Up`。

### 2. 检查端口是否暴露

```bash
docker-compose port api-gateway-mcp 8000
```

应该输出：`0.0.0.0:8000`

### 3. 测试 HTTP 访问

```bash
curl http://localhost:8000/
```

### 4. 查看日志

```bash
docker-compose logs api-gateway-mcp
```

应该看到类似输出：

```
[MCP 服务器] 启动 SSE 模式，监听 0.0.0.0:8000
[MCP 服务器] 访问地址: http://0.0.0.0:8000
[定时任务] 调度器已启动
```

## 常见问题

### 问题 1: 端口被占用

**错误信息**: `Address already in use`

**解决方案**:
1. 修改 `.env` 文件中的 `MCP_PORT` 为其他端口
2. 或停止占用端口的其他服务

### 问题 2: 无法从外部访问

**症状**: 容器内可以访问，但外部无法访问

**解决方案**:
1. 检查 `docker-compose.yml` 中的 `ports` 配置
2. 确认 `MCP_HOST` 设置为 `0.0.0.0`（不是 `localhost` 或 `127.0.0.1`）
3. 检查防火墙设置

### 问题 3: 服务启动失败

**症状**: 容器启动后立即退出

**解决方案**:
1. 查看容器日志：`docker-compose logs api-gateway-mcp`
2. 检查数据库文件是否存在：`ls -la data/api_gateway.db`
3. 检查配置文件是否正确

## 本地开发 vs Docker 部署

| 场景 | 运行模式 | 启动命令 | 访问方式 |
|------|---------|---------|---------|
| 本地开发（Cursor/Claude Desktop） | Stdio | `python -m app.main` | 通过 MCP 协议直接通信 |
| Docker 部署 | SSE | `python -m app.main --sse` | HTTP: `http://localhost:8000` |
| 团队协作 | SSE | `python -m app.main --sse` | HTTP: `http://<服务器IP>:8000` |

## 远程服务器部署

如果需要将 MCP 服务器部署到远程服务器供团队使用，请查看：

- [远程服务器 SSE 模式配置](MCP_REMOTE_SSE_CONFIG.md) - 完整的远程部署和客户端配置指南

## 相关文档

- [Docker 部署指南](DOCKER_DEPLOYMENT.md)
- [Docker 网络配置](DOCKER_NETWORK_CONFIG.md)
- [MCP 配置指南](MCP_CONFIGURATION.md) - 本地开发配置
