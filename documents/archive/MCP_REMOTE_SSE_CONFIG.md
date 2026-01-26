# 远程服务器 SSE 模式 MCP 配置指南

本文档说明如何在远程服务器上部署 MCP 服务器（SSE 模式），以及如何在客户端（Cursor/Claude Desktop）配置连接到远程服务器。

## 概述

### 使用场景

- **团队协作**: 多个开发者共享同一个 MCP 服务器
- **集中管理**: 统一管理 API 网关配置和模块
- **资源优化**: 服务器端运行，客户端无需安装 Python 环境

### 架构说明

```
┌─────────────────┐         HTTP/SSE          ┌──────────────────┐
│                 │  ──────────────────────>  │                  │
│  Cursor/Claude  │                           │  远程 MCP 服务器  │
│   (客户端)      │  <──────────────────────  │  (SSE 模式)      │
│                 │                           │                  │
└─────────────────┘                           └──────────────────┘
```

## 服务器端配置

### 1. 部署到远程服务器

#### 方式一：使用 Docker（推荐）

**步骤 1: 准备服务器环境**

```bash
# 在服务器上安装 Docker 和 Docker Compose
# Ubuntu/Debian
sudo apt-get update
sudo apt-get install docker.io docker-compose

# 或使用 Docker Desktop（Windows/Mac）
```

**步骤 2: 上传项目文件**

```bash
# 使用 scp 上传项目
scp -r api_gateway_mcp user@server:/opt/

# 或使用 git clone
ssh user@server
cd /opt
git clone <your-repo-url> api_gateway_mcp
```

**步骤 3: 配置环境变量**

在服务器上创建 `.env` 文件：

```env
# API 配置（根据实际情况修改）
API_BASE_URL=http://your-backend-server:8080
SWAGGER_BASE_URL=http://your-backend-server:8080

# MCP 服务器配置（SSE 模式）
MCP_HOST=0.0.0.0  # 监听所有网络接口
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

**步骤 4: 启动服务**

```bash
cd /opt/api_gateway_mcp
docker-compose up -d
```

**步骤 5: 验证服务**

```bash
# 检查容器状态
docker-compose ps

# 查看日志
docker-compose logs -f api-gateway-mcp

# 测试 HTTP 访问
curl http://localhost:8000/
```

#### 方式二：直接运行（不使用 Docker）

**步骤 1: 安装依赖**

```bash
# 在服务器上安装 Python 3.11+
python3 --version

# 创建虚拟环境
python3 -m venv venv
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

**步骤 2: 配置环境变量**

创建 `.env` 文件（同上）。

**步骤 3: 启动服务（SSE 模式）**

```bash
# 以 SSE 模式启动
python -m app.main --sse
```

**步骤 4: 使用进程管理器（可选）**

使用 `systemd` 或 `supervisor` 管理服务：

**systemd 服务文件** (`/etc/systemd/system/api-gateway-mcp.service`):

```ini
[Unit]
Description=API Gateway MCP Server
After=network.target

[Service]
Type=simple
User=your-user
WorkingDirectory=/opt/api_gateway_mcp
Environment="PATH=/opt/api_gateway_mcp/venv/bin"
ExecStart=/opt/api_gateway_mcp/venv/bin/python -m app.main --sse
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

启动服务：

```bash
sudo systemctl enable api-gateway-mcp
sudo systemctl start api-gateway-mcp
sudo systemctl status api-gateway-mcp
```

### 2. 配置防火墙

**开放 MCP 服务器端口**:

```bash
# Ubuntu/Debian (ufw)
sudo ufw allow 8000/tcp

# CentOS/RHEL (firewalld)
sudo firewall-cmd --permanent --add-port=8000/tcp
sudo firewall-cmd --reload

# 或使用 iptables
sudo iptables -A INPUT -p tcp --dport 8000 -j ACCEPT
```

### 3. 配置反向代理（可选，推荐生产环境）

使用 Nginx 作为反向代理，提供 HTTPS 支持：

**Nginx 配置** (`/etc/nginx/sites-available/api-gateway-mcp`):

```nginx
server {
    listen 80;
    server_name mcp.yourdomain.com;

    location / {
        proxy_pass http://localhost:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        # SSE 相关配置
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 86400;
    }
}
```

启用配置：

```bash
sudo ln -s /etc/nginx/sites-available/api-gateway-mcp /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

**配置 SSL（Let's Encrypt）**:

```bash
sudo apt-get install certbot python3-certbot-nginx
sudo certbot --nginx -d mcp.yourdomain.com
```

## 客户端配置

### 快速开始

**📋 可直接复制的配置文件**:

项目根目录提供了配置示例文件，可以直接复制使用：

- `mcp-config-remote-sse.json.example` - HTTP 连接（IP 地址）
- `mcp-config-remote-sse-https.json.example` - HTTPS 连接（域名）
- `mcp-config-remote-sse-with-auth.json.example` - HTTPS + 认证

**使用步骤**:

1. 复制对应的示例文件到配置目录
2. 修改 `url` 为你的服务器地址
3. 如果使用认证，修改 `headers` 中的 token

### Cursor 配置

**配置文件位置**:

**Windows:**
```
%APPDATA%\Cursor\User\globalStorage\saoudrizwan.claude-dev\settings\cline_mcp_settings.json
```

**macOS:**
```
~/Library/Application Support/Cursor/User/globalStorage/saoudrizwan.claude-dev/settings/cline_mcp_settings.json
```

**Linux:**
```
~/.config/Cursor/User/globalStorage/saoudrizwan.claude-dev/settings/cline_mcp_settings.json
```

**配置内容（SSE 模式 - HTTP）**:

```json
{
  "mcpServers": {
    "openapi-gateway": {
      "url": "http://your-server-ip:8000"
    }
  }
}
```

**💡 提示**: 可以直接复制项目根目录的 `mcp-config-remote-sse.json.example` 文件内容，修改 `your-server-ip` 为实际服务器 IP。

**配置内容（SSE 模式 - HTTPS）**:

```json
{
  "mcpServers": {
    "openapi-gateway": {
      "url": "https://mcp.yourdomain.com"
    }
  }
}
```

**💡 提示**: 可以直接复制项目根目录的 `mcp-config-remote-sse-https.json.example` 文件内容，修改 `mcp.yourdomain.com` 为实际域名。

**配置内容（SSE 模式 - HTTPS + 认证）**:

```json
{
  "mcpServers": {
    "openapi-gateway": {
      "url": "https://mcp.yourdomain.com",
      "headers": {
        "Authorization": "Bearer your-token-here"
      }
    }
  }
}
```

**💡 提示**: 可以直接复制项目根目录的 `mcp-config-remote-sse-with-auth.json.example` 文件内容，修改域名和 token。

### Claude Desktop 配置

**配置文件位置**:

**macOS:**
```
~/Library/Application Support/Claude/claude_desktop_config.json
```

**Windows:**
```
%APPDATA%\Claude\claude_desktop_config.json
```

**配置内容**（与 Cursor 相同）:

```json
{
  "mcpServers": {
    "openapi-gateway": {
      "url": "http://your-server-ip:8000"
    }
  }
}
```

**💡 提示**: 可以直接复制项目根目录的配置示例文件内容使用。

## 验证连接

### 1. 检查服务器端

```bash
# 查看服务日志
docker-compose logs -f api-gateway-mcp

# 或直接运行的服务
journalctl -u api-gateway-mcp -f

# 测试 HTTP 端点
curl http://localhost:8000/
```

### 2. 检查客户端

在 Cursor/Claude Desktop 中：

1. 打开 MCP 服务器设置
2. 查看连接状态
3. 应该显示 `openapi-gateway` 服务器已连接

### 3. 测试功能

在 Cursor/Claude 聊天中输入：

```
我想调用后端 API 获取用户信息。请帮我：
1. 先查看有哪些可用的 API 模块
2. 找到用户相关的 API
3. 查看获取用户信息的 API 详细定义
```

## 安全配置

### 1. 使用 HTTPS

**强烈建议在生产环境使用 HTTPS**：

- 使用 Nginx 反向代理 + Let's Encrypt SSL
- 或使用云服务商的负载均衡器（如 AWS ALB、Azure Application Gateway）

### 2. 添加认证（可选）

如果需要添加认证，可以：

**方式一：使用 Nginx 基础认证**

```nginx
location / {
    auth_basic "Restricted Access";
    auth_basic_user_file /etc/nginx/.htpasswd;
    proxy_pass http://localhost:8000;
    # ... 其他配置
}
```

**方式二：在应用层添加认证**

修改 `app/main.py`，添加认证中间件（需要根据 FastMCP 的 API 实现）。

### 3. 限制访问 IP

在 Nginx 中限制访问来源：

```nginx
location / {
    allow 192.168.1.0/24;  # 允许内网访问
    allow 10.0.0.0/8;      # 允许 VPN 访问
    deny all;              # 拒绝其他所有访问
    proxy_pass http://localhost:8000;
}
```

### 4. 使用 VPN

将 MCP 服务器部署在内网，通过 VPN 访问。

## 常见问题

### 问题 1: 无法连接到远程服务器

**症状**: 客户端无法连接到远程 MCP 服务器

**解决方案**:
1. 检查服务器防火墙是否开放端口
2. 检查服务器上的服务是否正常运行
3. 检查网络连接：`ping your-server-ip`
4. 检查端口是否可访问：`telnet your-server-ip 8000`
5. 检查服务器日志是否有错误

### 问题 2: 连接超时

**症状**: 连接建立后很快超时

**解决方案**:
1. 检查反向代理的超时配置
2. 检查网络延迟
3. 增加超时时间（如果使用 Nginx）

### 问题 3: SSL 证书错误

**症状**: 使用 HTTPS 时出现证书错误

**解决方案**:
1. 确保证书有效且未过期
2. 检查证书链是否完整
3. 如果使用自签名证书，需要在客户端添加证书信任

### 问题 4: 权限被拒绝

**症状**: 客户端连接时返回 403 或 401

**解决方案**:
1. 检查认证配置
2. 检查 IP 白名单设置
3. 检查 Nginx 访问控制规则

## 性能优化

### 1. 使用负载均衡

如果有多个 MCP 服务器实例，可以使用负载均衡：

```nginx
upstream mcp_servers {
    least_conn;
    server localhost:8000;
    server localhost:8001;
    server localhost:8002;
}

server {
    location / {
        proxy_pass http://mcp_servers;
        # ... 其他配置
    }
}
```

### 2. 启用缓存

对于不经常变化的资源，可以启用缓存（注意：MCP 资源可能不适合缓存）。

### 3. 监控和日志

- 使用 Prometheus + Grafana 监控服务状态
- 配置日志收集（如 ELK Stack）
- 设置告警规则

## 配置示例

### 完整配置示例

**服务器端 `.env`**:

```env
# API 配置
API_BASE_URL=http://backend-server:8080
SWAGGER_BASE_URL=http://backend-server:8080

# MCP 服务器配置
MCP_HOST=0.0.0.0
MCP_PORT=8000

# 定时任务
SERVICE_DISCOVERY_INTERVAL_MINUTES=15
CHANGE_DETECTION_INTERVAL_MINUTES=15

# 邮件通知
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USER=notify@example.com
SMTP_PASSWORD=your_password
SMTP_FROM=noreply@example.com
```

**客户端配置（Cursor/Claude Desktop）**:

**HTTP 连接（IP 地址）**:
```json
{
  "mcpServers": {
    "openapi-gateway": {
      "url": "http://192.168.1.100:8000"
    }
  }
}
```

**HTTPS 连接（域名）**:
```json
{
  "mcpServers": {
    "openapi-gateway": {
      "url": "https://mcp.yourdomain.com"
    }
  }
}
```

**HTTPS + 认证**:
```json
{
  "mcpServers": {
    "openapi-gateway": {
      "url": "https://mcp.yourdomain.com",
      "headers": {
        "Authorization": "Bearer your-token-here"
      }
    }
  }
}
```

### 快速复制配置

项目根目录提供了可直接复制的配置文件：

1. **`mcp-config-remote-sse.json.example`** - HTTP 连接配置
   - 适用于：内网部署、开发环境
   - 修改：将 `your-server-ip` 替换为实际服务器 IP

2. **`mcp-config-remote-sse-https.json.example`** - HTTPS 连接配置
   - 适用于：生产环境、公网部署
   - 修改：将 `mcp.yourdomain.com` 替换为实际域名

3. **`mcp-config-remote-sse-with-auth.json.example`** - HTTPS + 认证配置
   - 适用于：需要认证的生产环境
   - 修改：域名和 `your-token-here`

**使用方法**:

```bash
# 1. 复制配置文件到 Cursor 配置目录
# Windows
copy mcp-config-remote-sse.json.example "%APPDATA%\Cursor\User\globalStorage\saoudrizwan.claude-dev\settings\cline_mcp_settings.json"

# macOS
cp mcp-config-remote-sse.json.example ~/Library/Application\ Support/Cursor/User/globalStorage/saoudrizwan.claude-dev/settings/cline_mcp_settings.json

# 2. 编辑配置文件，修改服务器地址
# 3. 重启 Cursor/Claude Desktop
```

## 相关文档

- [Docker 部署指南](DOCKER_DEPLOYMENT.md)
- [Docker MCP SSE 模式配置](DOCKER_MCP_SSE.md)
- [MCP 配置指南](MCP_CONFIGURATION.md) - 本地开发配置
- [Docker 网络配置](DOCKER_NETWORK_CONFIG.md)
