# 测试运行指南

## 前置条件

### 1. 设置虚拟环境

在运行测试之前，需要先设置虚拟环境：

**Windows (PowerShell):**
```powershell
.\setup_venv.ps1
```

**Linux/Mac:**
```bash
chmod +x setup_venv.sh
./setup_venv.sh
```

### 2. 激活虚拟环境

**Windows (PowerShell):**
```powershell
.\venv\Scripts\Activate.ps1
```

**Windows (CMD):**
```cmd
venv\Scripts\activate.bat
```

**Linux/Mac:**
```bash
source venv/bin/activate
```

### 3. 安装依赖

如果虚拟环境已激活，依赖应该已经安装。如果需要重新安装：

```bash
pip install -r requirements.txt
```

开发/门禁额外依赖（Ruff、Mypy）：

```powershell
pip install -r requirements-dev.txt
```

## 质量门禁（Ruff + Mypy + Pytest + Docstring）

在项目根目录（PowerShell）：

```powershell
.\scripts\check_dev.ps1
```

可选：`-SkipMypy` 跳过 Mypy；`-DocstringStrict` 在存在未完成 docstring 待办时失败。

## 运行测试

### 方法 1: 使用测试脚本（推荐）

#### Windows (PowerShell)

**运行所有集成测试:**
```powershell
.\tests\run_tests.ps1
```

**运行特定测试文件:**
```powershell
.\tests\run_tests.ps1 integration/test_change_detection.py
```

**运行变更检测和通知相关测试:**
```powershell
.\tests\run_tests.ps1 integration/test_change_detection.py integration/test_notification_service.py integration/test_change_notification_integration_refactored.py
```

**带覆盖率报告:**
```powershell
.\tests\run_tests.ps1 -Coverage
```

#### Linux/Mac

**运行所有集成测试:**
```bash
chmod +x tests/run_tests.sh
./tests/run_tests.sh
```

**运行特定测试文件:**
```bash
./tests/run_tests.sh integration/test_change_detection.py
```

**带覆盖率报告:**
```bash
COVERAGE=true ./tests/run_tests.sh
```

### 方法 2: 直接使用 pytest

**确保虚拟环境已激活后:**

```bash
# 运行所有集成测试
pytest tests/integration/ -v

# 运行特定测试文件
pytest tests/integration/test_change_detection.py -v

# 运行特定测试用例
pytest tests/integration/test_change_detection.py::test_detect_new_api -v

# 运行变更检测和通知相关测试
pytest tests/integration/test_change_detection.py tests/integration/test_notification_service.py tests/integration/test_change_notification_integration_refactored.py -v
```

# 带覆盖率报告
pytest tests/integration/ --cov=app --cov-report=html --cov-report=term
```

## 测试文件说明

### 变更检测相关测试

- `test_change_detection.py` - 变更检测功能测试
  - 测试新增接口检测
  - 测试删除接口检测
  - 测试参数变更检测
  - 测试响应 schema 变更检测

- `test_notification_service.py` - 通知服务测试
  - 测试邮件通知
  - 测试飞书通知
  - 测试订阅者管理

- `test_change_notification_integration_refactored.py` - 集成测试（重构版）
  - 测试完整的变更检测和通知流程
  - 测试 MonitorService

### 其他测试

- `test_service_discovery.py` - 服务发现测试
- `test_http_repo.py` - HTTP 仓库测试
- `test_admin_gui.py` - 管理界面测试

## 常见问题

### 1. 虚拟环境未激活

**错误信息:**
```
No module named pytest
```

**解决方法:**
```powershell
# Windows
.\venv\Scripts\Activate.ps1

# Linux/Mac
source venv/bin/activate
```

### 2. 依赖未安装

**错误信息:**
```
ModuleNotFoundError: No module named 'deepdiff'
```

**解决方法:**
```bash
pip install -r requirements.txt
```

### 3. 测试失败

**检查:**
1. 虚拟环境是否已激活
2. 依赖是否已安装
3. 数据库文件是否存在（某些测试需要）
4. 查看详细的错误信息

### 4. PowerShell 执行策略限制

**错误信息:**
```
无法加载文件，因为在此系统上禁止运行脚本
```

**解决方法:**
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

## 测试覆盖率

生成覆盖率报告：

```bash
pytest tests/integration/ --cov=app --cov-report=html --cov-report=term
```

覆盖率报告会生成在 `htmlcov/index.html`，可以在浏览器中打开查看。

## 持续集成

如果需要在 CI/CD 中运行测试，确保：

1. 创建虚拟环境
2. 安装依赖
3. 运行测试

示例（GitHub Actions）:
```yaml
- name: Set up Python
  uses: actions/setup-python@v4
  with:
    python-version: '3.11'

- name: Install dependencies
  run: |
    python -m pip install --upgrade pip
    pip install -r requirements.txt

- name: Run tests
  run: |
    pytest tests/integration/ -v
```

## 快速开始

**Windows 用户:**

```powershell
# 1. 设置虚拟环境（如果还没有）
.\setup_venv.ps1

# 2. 运行所有集成测试
.\tests\run_tests.ps1

# 3. 运行变更检测和通知相关测试
.\tests\run_tests.ps1 integration/test_change_detection.py integration/test_notification_service.py integration/test_change_notification_integration_refactored.py
```

**Linux/Mac 用户:**

```bash
# 1. 设置虚拟环境（如果还没有）
chmod +x setup_venv.sh
./setup_venv.sh

# 2. 运行所有集成测试
chmod +x tests/run_tests.sh
./tests/run_tests.sh

# 3. 运行变更检测和通知相关测试
./tests/run_tests.sh integration/test_change_detection.py integration/test_notification_service.py integration/test_change_notification_integration_refactored.py
```

## 注意事项

1. **虚拟环境必须激活**: 所有测试命令都需要在激活的虚拟环境中运行
2. **数据库路径**: 某些测试使用临时数据库，不需要实际数据库文件
3. **网络请求**: 某些测试使用 `respx` mock HTTP 请求，不需要实际网络连接
4. **异步测试**: 使用 `pytest-asyncio` 运行异步测试
