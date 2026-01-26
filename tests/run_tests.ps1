# PowerShell 脚本：在虚拟环境中运行测试
# 用法: .\run_tests.ps1 [测试文件或目录]

param(
    [string]$TestPath = "integration",
    [switch]$Verbose = $false,
    [switch]$Coverage = $false
)

# 切换到项目根目录
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectRoot = Split-Path -Parent $scriptDir
Set-Location $projectRoot

Write-Host "=== 运行测试 ===" -ForegroundColor Green

# 检查虚拟环境是否存在
if (-not (Test-Path "venv")) {
    Write-Host "错误: 虚拟环境不存在，请先运行 .\setup_venv.ps1" -ForegroundColor Red
    exit 1
}

# 检查虚拟环境是否已激活
if (-not $env:VIRTUAL_ENV) {
    Write-Host "`n激活虚拟环境..." -ForegroundColor Yellow
    & .\venv\Scripts\Activate.ps1
    
    if ($LASTEXITCODE -ne 0) {
        Write-Host "错误: 无法激活虚拟环境" -ForegroundColor Red
        exit 1
    }
    Write-Host "虚拟环境已激活: $env:VIRTUAL_ENV" -ForegroundColor Green
} else {
    Write-Host "虚拟环境已激活: $env:VIRTUAL_ENV" -ForegroundColor Green
}

# 检查 pytest 是否已安装
Write-Host "`n检查依赖..." -ForegroundColor Yellow
$pytestInstalled = python -m pytest --version 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "pytest 未安装，正在安装依赖..." -ForegroundColor Yellow
    pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) {
        Write-Host "错误: 依赖安装失败" -ForegroundColor Red
        exit 1
    }
} else {
    Write-Host $pytestInstalled -ForegroundColor Cyan
}

# 构建 pytest 命令
$pytestArgs = @()

if ($Verbose) {
    $pytestArgs += "-v"
} else {
    $pytestArgs += "-v"  # 默认使用 verbose
}

if ($Coverage) {
    $pytestArgs += "--cov=app"
    $pytestArgs += "--cov-report=html"
    $pytestArgs += "--cov-report=term"
}

# 添加测试路径（相对于项目根目录）
if ($TestPath) {
    # 如果路径不包含 tests/，则添加
    if ($TestPath -notlike "tests/*") {
        $TestPath = "tests/$TestPath"
    }
    $pytestArgs += $TestPath
} else {
    $pytestArgs += "tests/integration"
}

# 运行测试
Write-Host "`n运行测试: pytest $($pytestArgs -join ' ')" -ForegroundColor Yellow
Write-Host "---" -ForegroundColor Gray

python -m pytest $pytestArgs

$testExitCode = $LASTEXITCODE

Write-Host "---" -ForegroundColor Gray

if ($testExitCode -eq 0) {
    Write-Host "`n✅ 所有测试通过！" -ForegroundColor Green
    
    if ($Coverage) {
        Write-Host "`n覆盖率报告已生成: htmlcov/index.html" -ForegroundColor Cyan
    }
} else {
    Write-Host "`n❌ 测试失败，退出码: $testExitCode" -ForegroundColor Red
}

exit $testExitCode
