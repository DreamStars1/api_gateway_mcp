# PowerShell 脚本：设置本地虚拟环境
# 用法: .\setup_venv.ps1

Write-Host "=== 设置本地开发环境 ===" -ForegroundColor Green

# 检查 Python 版本
Write-Host "`n检查 Python 版本..." -ForegroundColor Yellow
$pythonVersion = python --version 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "错误: 未找到 Python，请先安装 Python 3.11+" -ForegroundColor Red
    exit 1
}
Write-Host $pythonVersion -ForegroundColor Cyan

# 创建虚拟环境
Write-Host "`n创建虚拟环境..." -ForegroundColor Yellow
if (Test-Path "venv") {
    Write-Host "虚拟环境已存在，跳过创建" -ForegroundColor Yellow
} else {
    python -m venv venv
    Write-Host "虚拟环境创建成功" -ForegroundColor Green
}

# 激活虚拟环境
Write-Host "`n激活虚拟环境..." -ForegroundColor Yellow
& .\venv\Scripts\Activate.ps1

# 升级 pip
Write-Host "`n升级 pip..." -ForegroundColor Yellow
python -m pip install --upgrade pip

# 安装依赖
Write-Host "`n安装项目依赖..." -ForegroundColor Yellow
pip install -r requirements.txt

Write-Host "`n=== 环境设置完成 ===" -ForegroundColor Green
Write-Host "`n下一步:" -ForegroundColor Yellow
Write-Host "1. 激活虚拟环境: .\venv\Scripts\Activate.ps1" -ForegroundColor Cyan
Write-Host "2. 复制 .env.example 为 .env 并配置" -ForegroundColor Cyan
Write-Host "3. 将 Swagger 文档放入 data/api_docs.json" -ForegroundColor Cyan
Write-Host "4. 运行应用: python -m app.main" -ForegroundColor Cyan
