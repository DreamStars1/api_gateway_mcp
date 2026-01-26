# MCP 配置指南

本文档整合了 MCP 服务器的配置说明，包括本地开发（Stdio 模式）和远程部署（SSE 模式）的配置方法。

## 运行模式

MCP 服务器有两种运行模式：

1. **Stdio 模式**（标准输入输出）
   - 用于本地开发，如 Claude Desktop、Cursor
   - 通过管道直接通信，无法通过网络访问
   - 启动方式：`python -m app.main`

2. **SSE 模式**（Server-Sent Events，HTTP 服务器）
   - 用于 Docker 部署和团队协作
   - 通过 HTTP 协议提供服务，可以被外部访问
   - 启动方式：`python -m app.main --sse`

## 本地开发配置（Stdio 模式）

### Cursor 配置

1. 打开 Cursor 设置
2. 找到 MCP 服务器配置
3. 添加以下配置：

```json
{
  "mcpServers": {
    "openapi-gateway": {
      "command": "python",
      "args": ["-m", "app.main"],
      "env": {
        "PYTHONPATH": "D:\\api_gateway_mcp"
      },
      "cwd": "D:\\api_gateway_mcp"
    }
  }
}
```

**注意**: 将 `D:\\api_gateway_mcp` 替换为你的项目实际路径。

### 使用虚拟环境

如果使用虚拟环境，指定虚拟环境中的 Python：

```json
{
  "mcpServers": {
    "openapi-gateway": {
      "command": "D:\\api_gateway_mcp\\venv\\Scripts\\python.exe",
      "args": ["-m", "app.main"],
      "cwd": "D:\\api_gateway_mcp"
    }
  }
}
```

### 配置文件位置

**Cursor (Windows):**
```
%APPDATA%\Cursor\User\globalStorage\saoudrizwan.claude-dev\settings\cline_mcp_settings.json
```

**Cursor (macOS):**
```
~/Library/Application Support/Cursor/User/globalStorage/saoudrizwan.claude-dev/settings/cline_mcp_settings.json
```

**Cursor (Linux):**
```
~/.config/Cursor/User/globalStorage/saoudrizwan.claude-dev/settings/cline_mcp_settings.json
```

**Claude Desktop (macOS):**
```
~/Library/Application Support/Claude/claude_desktop_config.json
```

**Claude Desktop (Windows):**
```
%APPDATA%\Claude\claude_desktop_config.json
```

### 启动 MCP 服务器

#### 方式一：通过 Cursor/Claude 自动启动

配置完成后，Cursor/Claude 会自动启动 MCP 服务器。

#### 方式二：手动启动（用于调试）

```bash
# 激活虚拟环境
.\venv\Scripts\Activate.ps1  # Windows
source venv/bin/activate      # Linux/Mac

# 启动服务器
python -m app.main
```

应该看到输出：
```
[定时任务] 调度器已启动
[定时任务] 服务发现：每 15 分钟执行一次
[定时任务] 变更检测：每 15 分钟执行一次
```

## 远程服务器配置（SSE 模式）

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

### 服务器端部署

#### 方式一：使用 Docker（推荐）

**步骤 1: 准备服务器环境**

```bash
# 在服务器上安装 Docker 和 Docker Compose
# Ubuntu/Debian
sudo apt-get update
sudo apt-get install docker.io docker-compose
```

**步骤 2: 上传项目文件**

```bash
# 使用 git clone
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

**步骤 5: 配置防火墙**

```bash
# Ubuntu/Debian (ufw)
sudo ufw allow 8000/tcp

# CentOS/RHEL (firewalld)
sudo firewall-cmd --permanent --add-port=8000/tcp
sudo firewall-cmd --reload
```

详细部署说明请查看：[Docker 部署指南](DOCKER.md)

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

**步骤 2: 启动服务（SSE 模式）**

```bash
# 以 SSE 模式启动
python -m app.main --sse
```

**步骤 3: 使用进程管理器（可选）**

使用 `systemd` 管理服务：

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

### 客户端配置

#### 快速开始

**📋 可直接复制的配置文件**:

项目根目录提供了配置示例文件，可以直接复制使用：

- `mcp-config-remote-sse.json.example` - HTTP 连接（IP 地址）
- `mcp-config-remote-sse-https.json.example` - HTTPS 连接（域名）
- `mcp-config-remote-sse-with-auth.json.example` - HTTPS + 认证

**使用步骤**:

1. 复制对应的示例文件到配置目录
2. 修改 `url` 为你的服务器地址
3. 如果使用认证，修改 `headers` 中的 token

#### Cursor 配置（SSE 模式）

**配置文件位置**（与本地开发相同）:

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

**配置内容（HTTP 连接）**:

```json
{
  "mcpServers": {
    "openapi-gateway": {
      "url": "http://your-server-ip:8000"
    }
  }
}
```

**配置内容（HTTPS 连接）**:

```json
{
  "mcpServers": {
    "openapi-gateway": {
      "url": "https://mcp.yourdomain.com"
    }
  }
}
```

**配置内容（HTTPS + 认证）**:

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

#### Claude Desktop 配置

配置内容与 Cursor 相同，配置文件位置：

**macOS:**
```
~/Library/Application Support/Claude/claude_desktop_config.json
```

**Windows:**
```
%APPDATA%\Claude\claude_desktop_config.json
```

### 安全配置

#### 1. 使用 HTTPS

**强烈建议在生产环境使用 HTTPS**：

- 使用 Nginx 反向代理 + Let's Encrypt SSL
- 或使用云服务商的负载均衡器

#### 2. 配置反向代理（Nginx）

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

**配置 SSL（Let's Encrypt）**:

```bash
sudo apt-get install certbot python3-certbot-nginx
sudo certbot --nginx -d mcp.yourdomain.com
```

#### 3. 添加认证（可选）

**使用 Nginx 基础认证**:

```nginx
location / {
    auth_basic "Restricted Access";
    auth_basic_user_file /etc/nginx/.htpasswd;
    proxy_pass http://localhost:8000;
    # ... 其他配置
}
```

#### 4. 限制访问 IP

```nginx
location / {
    allow 192.168.1.0/24;  # 允许内网访问
    allow 10.0.0.0/8;      # 允许 VPN 访问
    deny all;              # 拒绝其他所有访问
    proxy_pass http://localhost:8000;
}
```

## 测试 MCP 功能

### 基础测试 Prompt

在 Cursor/Claude 聊天中输入以下 Prompt：

```
我想调用后端 API 获取用户信息。请帮我：
1. 先查看有哪些可用的 API 模块
2. 找到用户相关的 API
3. 查看获取用户信息的 API 详细定义
4. 生成调用该 API 的 JavaScript 代码
```

### 完整测试场景

#### 场景 1: 查询用户信息

```
作为前端开发者，我需要调用后端 API 获取用户详情。请帮我：
1. 查看所有可用的 API 模块
2. 找到用户相关的模块
3. 查看该模块下有哪些 API
4. 找到"获取用户详情"的 API
5. 查看该 API 的完整参数定义
6. 生成调用该 API 的 JavaScript fetch 代码，包括错误处理
```

#### 场景 2: 创建订单

```
我需要调用后端 API 创建一个订单。请帮我：
1. 查看所有可用的 API 模块
2. 找到订单相关的模块
3. 查看该模块下有哪些 API
4. 找到"创建订单"的 API
5. 查看该 API 的完整参数定义（包括请求体结构）
6. 生成调用该 API 的 JavaScript 代码，使用示例数据
```

#### 场景 3: 处理路径参数

```
我需要根据用户 ID 获取用户的订单列表。请帮我：
1. 查看所有可用的 API 模块
2. 找到订单相关的模块
3. 查看该模块下有哪些 API
4. 找到"获取用户订单列表"的 API（可能包含路径参数如 /api/users/{userId}/orders）
5. 查看该 API 的完整参数定义
6. 生成调用该 API 的代码，正确替换路径参数
```

### 验证要点

使用这些 Prompt 测试时，应该验证：

1. ✅ **是否遵循三级查询流程**
   - 是否先调用 `mcp://gateway/modules`
   - 是否再调用 `mcp://gateway/docs/{module}`
   - 是否最后调用 `mcp://gateway/api/{module}/{path}/{method}`

2. ✅ **是否正确使用参数**
   - 是否根据 API 定义构建参数
   - 是否正确处理路径参数
   - 是否正确构建请求体

3. ✅ **生成的代码质量**
   - 代码是否完整可用
   - 是否包含错误处理
   - 是否包含类型定义（TypeScript）

4. ✅ **错误处理能力**
   - 是否能根据错误信息修正参数
   - 是否能提供有用的调试信息

## 常见问题

### 问题 1: MCP 服务器无法启动

**症状**: Cursor/Claude 无法连接到 MCP 服务器

**解决方案**:
1. 检查 Python 路径是否正确
2. 检查项目路径是否正确
3. 检查虚拟环境是否激活
4. 查看错误日志

### 问题 2: 无法访问 MCP 资源

**症状**: LLM 无法调用 `mcp://gateway/modules` 等资源

**解决方案**:
1. 检查 `.cursorrules` 文件是否在项目根目录
2. 检查 MCP 服务器是否正常运行
3. 检查数据库文件是否存在
4. 检查 Swagger 服务是否可访问
5. 重启 Cursor/Claude

### 问题 3: 无法连接到远程服务器

**症状**: 客户端无法连接到远程 MCP 服务器

**解决方案**:
1. 检查服务器防火墙是否开放端口
2. 检查服务器上的服务是否正常运行
3. 检查网络连接：`ping your-server-ip`
4. 检查端口是否可访问：`telnet your-server-ip 8000`
5. 检查服务器日志是否有错误

### 问题 4: 421 Misdirected Request 错误

**原因**：客户端使用 IP 地址访问，但服务器校验 Host header 失败。

**解决方案**：服务器已配置 `allowed_hosts=["*"]`，允许所有 Host header。如果仍然出现此错误，请检查：
- 客户端是否正确使用 GET 方法请求 `/sse` 端点（不是 POST）
- 网络连接是否正常
- 防火墙是否开放了端口

### 问题 5: SSL 证书错误

**症状**: 使用 HTTPS 时出现证书错误

**解决方案**:
1. 确保证书有效且未过期
2. 检查证书链是否完整
3. 如果使用自签名证书，需要在客户端添加证书信任

## 相关文档

- [Docker 部署指南](DOCKER.md) - Docker 环境部署说明
- [邮件通知配置](EMAIL_CONFIGURATION.md) - 邮件配置说明
- [本地开发指南](LOCAL_DEVELOPMENT.md) - 本地开发环境设置
