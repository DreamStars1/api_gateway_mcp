# Docker 启动脚本 (PowerShell)

Write-Host "启动 API Gateway MCP Server..." -ForegroundColor Green
Write-Host ""
Write-Host "重要提示: Docker 环境必须使用 host.docker.internal，不能使用 localhost！" -ForegroundColor Yellow
Write-Host "   详细说明: documents/DOCKER_QUICK_START.md" -ForegroundColor Cyan
Write-Host ""

# 检查 .env 文件
if (-not (Test-Path .env)) {
    Write-Host "警告: .env 文件不存在，将使用默认配置" -ForegroundColor Yellow
    Write-Host "提示: 可以复制 .env.example 创建 .env 文件" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "创建 .env 文件:" -ForegroundColor Cyan
    Write-Host "  Copy-Item .env.example .env" -ForegroundColor White
    Write-Host ""
    Write-Host "重要: Docker 环境必须使用 host.docker.internal，不能使用 localhost！" -ForegroundColor Red
    Write-Host "   详细说明: documents/DOCKER_QUICK_START.md" -ForegroundColor Cyan
} else {
    # 检查 .env 文件中是否使用了 localhost（Docker 环境问题）
    $envContent = Get-Content .env -Raw -ErrorAction SilentlyContinue
    if ($envContent) {
        $hasSwaggerLocalhost = $envContent -match "SWAGGER_BASE_URL.*localhost"
        $hasApiLocalhost = $envContent -match "API_BASE_URL.*localhost"
        if ($hasSwaggerLocalhost -or $hasApiLocalhost) {
            Write-Host ""
            Write-Host "警告: 检测到 .env 文件中使用了 localhost" -ForegroundColor Yellow
            Write-Host "   Docker 环境中，localhost 指向容器自身，不是宿主机！" -ForegroundColor Yellow
            Write-Host "   解决方案: 将 localhost 改为 host.docker.internal" -ForegroundColor Cyan
            Write-Host "   例如: SWAGGER_BASE_URL=http://host.docker.internal:8081" -ForegroundColor White
            Write-Host "   详细说明: documents/DOCKER_QUICK_START.md" -ForegroundColor Cyan
            Write-Host ""
        }
    }
}

# 创建数据目录
if (-not (Test-Path data)) {
    New-Item -ItemType Directory -Path data | Out-Null
}

# 构建并启动服务
docker-compose up -d

Write-Host "服务已启动" -ForegroundColor Green
Write-Host ""
Write-Host "服务状态:" -ForegroundColor Cyan
docker-compose ps

Write-Host ""
Write-Host "查看日志:" -ForegroundColor Cyan
Write-Host "  docker-compose logs -f api-gateway-mcp"
Write-Host ""
Write-Host "访问管理界面:" -ForegroundColor Cyan
Write-Host "  http://localhost:8501"
Write-Host ""
Write-Host "停止服务:" -ForegroundColor Cyan
Write-Host "  docker-compose down"
