# 邮件通知配置指南

## 配置方式

邮件通知配置支持两种方式：**本地开发环境** 和 **Docker 部署环境**。

---

## 一、本地开发环境配置

### 方式一：使用 `.env` 文件（推荐）

在项目根目录创建或编辑 `.env` 文件：

```env
# 邮件通知配置
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USER=your_email@example.com
SMTP_PASSWORD=your_password_here
SMTP_FROM=noreply@example.com
```

**配置步骤：**

1. 复制示例文件：
   ```bash
   # Windows
   Copy-Item .env.example .env
   
   # Linux/Mac
   cp .env.example .env
   ```

2. 编辑 `.env` 文件，填入你的邮箱配置

3. 重启应用使配置生效

### 方式二：使用系统环境变量

**Windows (PowerShell):**
```powershell
$env:SMTP_HOST="smtp.example.com"
$env:SMTP_PORT="587"
$env:SMTP_USER="your_email@example.com"
$env:SMTP_PASSWORD="your_password_here"
$env:SMTP_FROM="noreply@example.com"
```

**Linux/Mac:**
```bash
export SMTP_HOST="smtp.example.com"
export SMTP_PORT="587"
export SMTP_USER="your_email@example.com"
export SMTP_PASSWORD="your_password_here"
export SMTP_FROM="noreply@example.com"
```

**注意**: 使用环境变量时，需要在每次启动应用前设置，或者添加到系统环境变量中。

---

## 二、Docker 部署环境配置

### 方式一：使用 `.env` 文件（推荐）

Docker Compose 会自动读取项目根目录的 `.env` 文件。

**配置步骤：**

1. 在项目根目录创建或编辑 `.env` 文件：
   ```env
   # 邮件通知配置
   SMTP_HOST=smtp.example.com
   SMTP_PORT=587
   SMTP_USER=your_email@example.com
   SMTP_PASSWORD=your_password_here
   SMTP_FROM=noreply@example.com
   ```

2. `docker-compose.yml` 会自动读取这些环境变量：
   ```yaml
   environment:
     - SMTP_HOST=${SMTP_HOST:-localhost}
     - SMTP_PORT=${SMTP_PORT:-587}
     - SMTP_USER=${SMTP_USER:-}
     - SMTP_PASSWORD=${SMTP_PASSWORD:-}
     - SMTP_FROM=${SMTP_FROM:-}
   ```

3. 重启容器使配置生效：
   ```bash
   docker-compose down
   docker-compose up -d
   ```

### 方式二：直接在 docker-compose.yml 中配置

编辑 `docker-compose.yml` 文件，在 `environment` 部分直接设置：

```yaml
services:
  api-gateway-mcp:
    environment:
      - SMTP_HOST=smtp.example.com
      - SMTP_PORT=587
      - SMTP_USER=your_email@example.com
      - SMTP_PASSWORD=your_password_here
      - SMTP_FROM=noreply@example.com
```

**注意**: 这种方式会将密码明文写入配置文件，不推荐用于生产环境。

### 方式三：使用 Docker Secrets（生产环境推荐）

对于生产环境，建议使用 Docker Secrets 或环境变量文件：

1. 创建 `.env.production` 文件（不要提交到 Git）：
   ```env
   SMTP_PASSWORD=your_password_here
   ```

2. 在 `docker-compose.yml` 中使用：
   ```yaml
   env_file:
     - .env.production
   ```

---

## 配置项说明

| 配置项 | 环境变量名 | 说明 | 默认值 | 是否必需 |
|--------|-----------|------|--------|---------|
| SMTP 服务器 | `SMTP_HOST` | SMTP 服务器地址 | `localhost` | 是 |
| SMTP 端口 | `SMTP_PORT` | SMTP 服务器端口（通常 587 或 465） | `587` | 是 |
| SMTP 用户名 | `SMTP_USER` | 发件邮箱账号 | 空 | 是 |
| **SMTP 密码** | `SMTP_PASSWORD` | **发件邮箱密码或授权码** | 空 | **是** |
| 发件人地址 | `SMTP_FROM` | 发件人邮箱地址 | 空 | 是 |

---

## 常见邮箱服务配置

### Gmail

```env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_email@gmail.com
SMTP_PASSWORD=your_app_password  # 需要使用应用专用密码
SMTP_FROM=your_email@gmail.com
```

**注意**: Gmail 需要使用 [应用专用密码](https://support.google.com/accounts/answer/185833)，而不是普通密码。

### 163 邮箱

```env
SMTP_HOST=smtp.163.com
SMTP_PORT=25
SMTP_USER=your_email@163.com
SMTP_PASSWORD=your_authorization_code  # 需要使用授权码
SMTP_FROM=your_email@163.com
```

### QQ 邮箱

```env
SMTP_HOST=smtp.qq.com
SMTP_PORT=587
SMTP_USER=your_email@qq.com
SMTP_PASSWORD=your_authorization_code  # 需要使用授权码
SMTP_FROM=your_email@qq.com
```

### 企业邮箱（腾讯企业邮箱）

```env
SMTP_HOST=smtp.exmail.qq.com
SMTP_PORT=587
SMTP_USER=your_email@company.com
SMTP_PASSWORD=your_password
SMTP_FROM=your_email@company.com
```

### Outlook/Hotmail

```env
SMTP_HOST=smtp-mail.outlook.com
SMTP_PORT=587
SMTP_USER=your_email@outlook.com
SMTP_PASSWORD=your_password
SMTP_FROM=your_email@outlook.com
```

---

## 配置对比表

| 配置方式 | 本地开发 | Docker 部署 | 推荐度 |
|---------|---------|------------|--------|
| `.env` 文件 | ✅ 支持 | ✅ 支持 | ⭐⭐⭐⭐⭐ |
| 系统环境变量 | ✅ 支持 | ❌ 不支持 | ⭐⭐⭐ |
| docker-compose.yml | ❌ 不支持 | ✅ 支持 | ⭐⭐ |
| Docker Secrets | ❌ 不支持 | ✅ 支持（生产） | ⭐⭐⭐⭐ |

---

## 安全建议

### 1. 不要提交密码到 Git

确保 `.env` 文件已添加到 `.gitignore`：

```gitignore
.env
.env.local
.env.*.local
.env.production
```

### 2. 使用应用专用密码或授权码

大多数邮箱服务商都要求使用应用专用密码或授权码，而不是普通登录密码：

- **Gmail**: 使用 [应用专用密码](https://support.google.com/accounts/answer/185833)
- **163/QQ 邮箱**: 需要在邮箱设置中开启 SMTP 服务并获取授权码
- **企业邮箱**: 通常使用普通密码即可

### 3. 生产环境使用密钥管理

在生产环境中，建议使用：
- Docker Secrets
- Kubernetes Secrets
- AWS Secrets Manager
- 其他密钥管理服务

---

## 验证配置

### 本地环境

1. 检查配置是否加载：
   ```python
   from app.infrastructure.config import settings
   print(settings.smtp_host)  # 应该显示你配置的值
   ```

2. 在管理界面的「定时任务」页面查看配置（不显示密码）

3. 添加邮件订阅者，手动触发变更检测，查看是否能收到邮件

### Docker 环境

1. 检查容器环境变量：
   ```bash
   docker-compose exec api-gateway-mcp env | grep SMTP
   ```

2. 查看容器日志：
   ```bash
   docker-compose logs api-gateway-mcp | grep -i smtp
   ```

3. 测试发送邮件（同上）

---

## 故障排除

### 问题 1: 认证失败

**错误信息**: `SMTPAuthenticationError`

**解决方案**:
1. 检查用户名和密码是否正确
2. 确认是否使用了授权码/应用专用密码
3. 检查邮箱是否开启了 SMTP 服务

### 问题 2: 连接超时

**错误信息**: `SMTPConnectError` 或连接超时

**解决方案**:
1. 检查 SMTP 服务器地址和端口是否正确
2. 检查防火墙设置
3. Docker 环境：检查网络配置，可能需要使用 `host.docker.internal` 访问宿主机服务

### 问题 3: SSL/TLS 错误

**错误信息**: `SSLError` 或 TLS 相关错误

**解决方案**:
1. 确认端口号正确（587 通常使用 STARTTLS，465 使用 SSL）
2. 检查系统时间是否正确
3. 某些邮箱服务可能需要特定的 SSL/TLS 配置

### 问题 4: Docker 环境变量未生效

**解决方案**:
1. 确认 `.env` 文件在项目根目录
2. 检查 `docker-compose.yml` 中的环境变量配置
3. 重启容器：`docker-compose restart api-gateway-mcp`

---

## 完整配置示例

### 本地开发环境 `.env` 文件

```env
# API 配置
API_BASE_URL=http://localhost:8080
SWAGGER_BASE_URL=http://localhost:8080

# 定时任务配置
SERVICE_DISCOVERY_INTERVAL_MINUTES=15
CHANGE_DETECTION_INTERVAL_MINUTES=15

# 邮件通知配置
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_email@gmail.com
SMTP_PASSWORD=your_app_password_here
SMTP_FROM=your_email@gmail.com
```

### Docker 环境 `.env` 文件

```env
# API 配置
API_BASE_URL=http://host.docker.internal:8080
SWAGGER_BASE_URL=http://host.docker.internal:8080

# 定时任务配置
SERVICE_DISCOVERY_INTERVAL_MINUTES=15
CHANGE_DETECTION_INTERVAL_MINUTES=15

# 邮件通知配置
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_email@gmail.com
SMTP_PASSWORD=your_app_password_here
SMTP_FROM=your_email@gmail.com
```

---

## 相关文件

- 配置文件: `app/infrastructure/config.py`
- 通知服务: `app/infrastructure/adapters/notification_service.py`
- Docker 配置: `docker-compose.yml`
- 配置示例: `.env.example`
