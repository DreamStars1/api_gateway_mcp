#!/bin/bash
# Docker 启动脚本

echo "🚀 启动 API Gateway MCP Server..."
echo ""
echo "⚠️  重要提示: Docker 环境必须使用 host.docker.internal，不能使用 localhost！"
echo "   详细说明: documents/DOCKER_QUICK_START.md"
echo ""

# 检查 .env 文件
if [ ! -f .env ]; then
    echo "⚠️  警告: .env 文件不存在，将使用默认配置"
    echo "💡 提示: 可以复制 .env.example 创建 .env 文件"
    echo ""
    echo "📝 创建 .env 文件:"
    echo "  cp .env.example .env"
    echo ""
    echo "⚠️  重要: Docker 环境必须使用 host.docker.internal，不能使用 localhost！"
    echo "   详细说明: documents/DOCKER_QUICK_START.md"
else
    # 检查 .env 文件中是否使用了 localhost（Docker 环境问题）
    if grep -q "SWAGGER_BASE_URL.*localhost" .env || grep -q "API_BASE_URL.*localhost" .env; then
        echo ""
        echo "⚠️  警告: 检测到 .env 文件中使用了 localhost"
        echo "   Docker 环境中，localhost 指向容器自身，不是宿主机！"
        echo "   💡 解决方案: 将 localhost 改为 host.docker.internal"
        echo "   例如: SWAGGER_BASE_URL=http://host.docker.internal:8081"
        echo "   详细说明: documents/DOCKER_QUICK_START.md"
        echo ""
    fi
fi

# 创建数据目录
mkdir -p data

# 构建并启动服务
docker-compose up -d

echo "✅ 服务已启动"
echo ""
echo "📋 服务状态:"
docker-compose ps

echo ""
echo "📝 查看日志:"
echo "  docker-compose logs -f api-gateway-mcp"
echo ""
echo "🌐 访问管理界面:"
echo "  http://localhost:8501"
echo ""
echo "🛑 停止服务:"
echo "  docker-compose down"
