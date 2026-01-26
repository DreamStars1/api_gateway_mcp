# Docker 网络配置说明

## 问题说明

Docker 容器默认使用独立的网络命名空间，容器内的 `localhost` 指向容器自身，**不是宿主机**。

如果 Swagger 服务运行在宿主机上（例如 `http://localhost:8080`），容器内使用 `localhost` 无法访问到宿主机的服务。

## 解决方案

### 方案一：使用 `host.docker.internal`（推荐）

`host.docker.internal` 是 Docker 提供的特殊主机名，用于从容器内访问宿主机服务。

#### 1. 配置 docker-compose.yml

`docker-compose.yml` 已配置 `extra_hosts`，支持 `host.docker.internal`：

```yaml
extra_hosts:
  - "host.docker.internal:host-gateway"
```

#### 2. 配置 .env 文件

在 `.env` 文件中使用 `host.docker.internal`：

```env
# 如果 Swagger 服务在宿主机上
SWAGGER_BASE_URL=http://host.docker.internal:8080
API_BASE_URL=http://host.docker.internal:8080
```

#### 3. 验证配置

启动容器后，可以在容器内测试：

```bash
# 进入容器
docker-compose exec api-gateway-mcp bash

# 测试连接（如果容器内有 curl）
curl http://host.docker.internal:8080/swagger-resources

# 或使用 Python 测试
python -c "import httpx; print(httpx.get('http://host.docker.internal:8080/swagger-resources').status_code)"
```

### 方案二：使用宿主机 IP 地址

如果 `host.docker.internal` 不可用（某些 Linux 系统），可以使用宿主机的实际 IP 地址。

#### 1. 获取宿主机 IP

**Windows:**
```powershell
ipconfig
# 查找 IPv4 地址，例如：192.168.1.100
```

**Linux/Mac:**
```bash
# 方法 1：使用 hostname
hostname -I | awk '{print $1}'

# 方法 2：使用 ip 命令
ip route show default | awk '/default/ {print $3}'
```

#### 2. 配置 .env 文件

```env
# 使用宿主机 IP（替换为实际 IP）
SWAGGER_BASE_URL=http://192.168.1.100:8080
API_BASE_URL=http://192.168.1.100:8080
```

**注意**: 如果宿主机 IP 是动态的，这种方式需要经常更新。

### 方案三：使用 host 网络模式（仅 Linux）

**仅适用于 Linux 系统**，Windows 和 Mac 的 Docker Desktop 不支持。

在 `docker-compose.yml` 中：

```yaml
services:
  api-gateway-mcp:
    network_mode: "host"
    # 其他配置...
```

使用 host 网络模式后，容器直接使用宿主机的网络，可以直接使用 `localhost`。

**缺点**: 
- 仅支持 Linux
- 容器端口会直接暴露在宿主机上
- 安全性较低

### 方案四：使用 Docker 网络（如果后端也在 Docker 中）

如果 Swagger 服务也在 Docker 容器中运行，可以使用 Docker 服务名：

```env
# 如果后端服务名为 backend-service
SWAGGER_BASE_URL=http://backend-service:8080
API_BASE_URL=http://backend-service:8080
```

## 配置示例

### 场景 1: Swagger 服务在宿主机上（最常见）

**.env 文件:**
```env
SWAGGER_BASE_URL=http://host.docker.internal:8080
API_BASE_URL=http://host.docker.internal:8080
```

### 场景 2: Swagger 服务在另一个 Docker 容器中

**docker-compose.yml:**
```yaml
services:
  backend-service:
    # 后端服务配置
    ports:
      - "8080:8080"
  
  api-gateway-mcp:
    # 使用服务名访问
    environment:
      - SWAGGER_BASE_URL=http://backend-service:8080
```

### 场景 3: Swagger 服务在远程服务器上

**.env 文件:**
```env
SWAGGER_BASE_URL=http://192.168.1.200:8080
API_BASE_URL=http://192.168.1.200:8080
```

## 验证网络连接

### 方法 1: 在容器内测试

```bash
# 进入容器
docker-compose exec api-gateway-mcp bash

# 测试连接
python -c "
import httpx
try:
    response = httpx.get('http://host.docker.internal:8080/swagger-resources', timeout=5)
    print(f'连接成功: {response.status_code}')
except Exception as e:
    print(f'连接失败: {e}')
"
```

### 方法 2: 查看应用日志

```bash
# 查看容器日志
docker-compose logs api-gateway-mcp

# 实时查看日志
docker-compose logs -f api-gateway-mcp
```

如果看到连接错误，说明网络配置有问题。

### 方法 3: 在管理界面测试

1. 访问管理界面: http://localhost:8501
2. 进入「模块管理」页面
3. 点击「同步模块」
4. 查看是否成功

## 常见问题

### 问题 1: `host.docker.internal` 不可用

**症状**: 容器内无法解析 `host.docker.internal`

**解决方案**:
1. 确认 `docker-compose.yml` 中有 `extra_hosts` 配置
2. 如果仍不可用，使用宿主机 IP 地址
3. Linux 系统可以考虑使用 `network_mode: "host"`

### 问题 2: 连接超时

**症状**: 容器内可以解析地址，但连接超时

**解决方案**:
1. 检查宿主机防火墙是否允许容器访问
2. 确认 Swagger 服务是否在运行
3. 检查端口是否正确
4. 尝试使用宿主机 IP 而不是 `host.docker.internal`

### 问题 3: 连接被拒绝

**症状**: 连接被拒绝（Connection refused）

**解决方案**:
1. 确认 Swagger 服务正在运行
2. 检查服务是否监听在 `0.0.0.0` 而不是 `127.0.0.1`
3. 确认端口号正确

## 最佳实践

1. **开发环境**: 使用 `host.docker.internal`（最简单）
2. **生产环境**: 
   - 如果后端在 Docker 中，使用服务名
   - 如果后端在宿主机上，使用 `host.docker.internal` 或宿主机 IP
   - 如果后端在远程服务器，使用服务器 IP 或域名

3. **配置管理**: 
   - 使用 `.env` 文件管理配置
   - 不同环境使用不同的 `.env` 文件（`.env.development`, `.env.production`）

## 相关文档

- [Docker 部署指南](DOCKER_DEPLOYMENT.md)
- [邮件通知配置](EMAIL_CONFIGURATION.md)
