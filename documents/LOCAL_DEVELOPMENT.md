# 本地开发环境设置指南

## 概述

除了 Docker 容器部署，项目还支持本地虚拟环境开发。本地开发环境更适合：
- 快速迭代开发
- 调试和测试
- 代码热重载
- IDE 集成

## 环境要求

- **Python**: 3.11 或更高版本
- **操作系统**: Windows / Linux / macOS
- **包管理器**: pip（Python 自带）

## 快速设置

### Windows (PowerShell)

```powershell
# 一键设置（推荐）
.\setup_venv.ps1

# 如果遇到执行策略错误，先运行：
Set-ExecutionPolicy RemoteSigned -Scope CurrentUser
```

### Linux/Mac

```bash
# 一键设置（推荐）
chmod +x setup_venv.sh
./setup_venv.sh
```

## 手动设置步骤

### 1. 创建虚拟环境

```bash
# Windows/Linux/Mac 通用
python -m venv venv

# 或使用 python3
python3 -m venv venv
```

### 2. 激活虚拟环境

**Windows (PowerShell)**:
```powershell
.\venv\Scripts\Activate.ps1
```

**Windows (CMD)**:
```cmd
venv\Scripts\activate.bat
```

**Linux/Mac**:
```bash
source venv/bin/activate
```

激活成功后，命令行提示符前会显示 `(venv)`。

### 3. 升级 pip

```bash
python -m pip install --upgrade pip
```

### 4. 安装项目依赖

```bash
pip install -r requirements.txt
```

### 5. 配置环境变量

> **提示**：复制 `.env.example` 后，切勿将 `.env` 或数据库文件提交到 Git（已通过 `.gitignore` 忽略）。

```bash
# 复制配置示例文件
# Windows:
Copy-Item .env.example .env

# Linux/Mac:
cp .env.example .env
```

编辑 `.env` 文件，配置必要的参数：

```env
# 必需配置（端口需与实际 Swagger 服务一致）
API_BASE_URL=http://localhost:8080
API_AUTH_TOKEN=your_token_here

# 可选配置（有默认值）
SWAGGER_DOC_PATH=data/api_docs.json
RATE_LIMIT_MAX=100
RATE_LIMIT_PER_SECOND=50.0
```

### 6. 准备 Swagger 文档

将你的 Swagger/OpenAPI JSON 文档放入 `data/api_docs.json`。

### 7. 运行应用

```bash
python -m app.main
```

## 开发工作流

### 日常开发

```bash
# 1. 激活虚拟环境
.\venv\Scripts\Activate.ps1  # Windows
# 或
source venv/bin/activate      # Linux/Mac

# 2. 运行应用
python -m app.main

# 3. 运行测试（开发中）
pytest tests/

# 4. 质量门禁（推荐）
pip install -r requirements-dev.txt
.\scripts\check_dev.ps1
# 可选：仅 docstring 待办非空失败
# .\scripts\check_dev.ps1 -DocstringStrict
```

### 退出虚拟环境

```bash
deactivate
```

## 依赖管理

### 查看已安装的包

```bash
pip list
```

### 查看项目依赖

```bash
pip freeze > requirements.txt
```

### 安装新依赖

```bash
# 安装单个包
pip install package_name

# 更新 requirements.txt
pip freeze > requirements.txt
```

### 更新依赖

```bash
# 升级所有包到最新版本
pip install --upgrade -r requirements.txt

# 升级单个包
pip install --upgrade package_name
```

## IDE 配置

### VS Code

1. 打开项目文件夹
2. VS Code 会自动检测虚拟环境
3. 选择 Python 解释器：`Ctrl+Shift+P` → "Python: Select Interpreter" → 选择 `venv` 中的解释器

### PyCharm

1. File → Settings → Project → Python Interpreter
2. 点击齿轮图标 → Add
3. 选择 "Existing environment"
4. 选择 `venv/Scripts/python.exe` (Windows) 或 `venv/bin/python` (Linux/Mac)

## 常见问题

### 1. PowerShell 执行策略错误

**错误信息**:
```
无法加载文件，因为在此系统上禁止运行脚本
```

**解决方法**:
```powershell
# 以管理员身份运行 PowerShell
Set-ExecutionPolicy RemoteSigned -Scope CurrentUser
```

### 2. 虚拟环境激活失败

**检查**:
- 确保虚拟环境已创建（`venv` 文件夹存在）
- 使用正确的激活脚本路径
- Windows 可能需要使用 `activate.bat` 而不是 `Activate.ps1`

### 3. 依赖安装失败

**解决方法**:
```bash
# 升级 pip
python -m pip install --upgrade pip

# 使用国内镜像（如果网络慢）
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

### 4. 模块导入错误

**检查**:
- 虚拟环境已激活
- 依赖已正确安装
- Python 解释器指向虚拟环境

### 5. 端口被占用

**解决方法**:
- 修改 `.env` 中的端口配置
- 或关闭占用端口的进程

## 虚拟环境 vs Docker

| 特性 | 虚拟环境 | Docker |
|------|---------|--------|
| 设置速度 | 快 | 中等 |
| 资源占用 | 低 | 中等 |
| 隔离性 | 中等 | 高 |
| 跨平台 | 需要配置 | 完全一致 |
| 适合场景 | 开发、测试 | 生产、部署 |

**建议**:
- **开发阶段**: 使用虚拟环境
- **生产部署**: 使用 Docker

## 下一步

设置好本地环境后，可以：

1. 查看 [开发计划](DEVELOPMENT_PLAN.md) 了解开发流程
2. 查看 [任务清单](../TODO.md) 了解具体任务
3. 开始实现阶段 3 的功能

## 相关文档

- [架构文档](ARCHITECTURE.md)
- [开发计划](DEVELOPMENT_PLAN.md)
- [阶段完成文档](PHASE_1_2_COMPLETED.md)
