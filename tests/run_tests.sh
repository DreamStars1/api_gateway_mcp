#!/bin/bash
# Bash 脚本：在虚拟环境中运行测试（Linux/Mac）
# 用法: ./run_tests.sh [测试文件或目录]

TEST_PATH="${1:-integration}"
VERBOSE="${VERBOSE:-true}"
COVERAGE="${COVERAGE:-false}"

# 切换到项目根目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_ROOT" || exit 1

echo "=== 运行测试 ==="

# 检查虚拟环境是否存在
if [ ! -d "venv" ]; then
    echo "错误: 虚拟环境不存在，请先运行 ./setup_venv.sh"
    exit 1
fi

# 激活虚拟环境
echo ""
echo "激活虚拟环境..."
source venv/bin/activate

if [ $? -ne 0 ]; then
    echo "错误: 无法激活虚拟环境"
    exit 1
fi

echo "虚拟环境已激活: $VIRTUAL_ENV"

# 检查 pytest 是否已安装
echo ""
echo "检查依赖..."
if ! python -m pytest --version > /dev/null 2>&1; then
    echo "pytest 未安装，正在安装依赖..."
    pip install -r requirements.txt
    if [ $? -ne 0 ]; then
        echo "错误: 依赖安装失败"
        exit 1
    fi
else
    python -m pytest --version
fi

# 构建 pytest 命令
PYTEST_ARGS=()

if [ "$VERBOSE" = "true" ]; then
    PYTEST_ARGS+=("-v")
fi

if [ "$COVERAGE" = "true" ]; then
    PYTEST_ARGS+=("--cov=app")
    PYTEST_ARGS+=("--cov-report=html")
    PYTEST_ARGS+=("--cov-report=term")
fi

# 添加测试路径（相对于项目根目录）
if [[ "$TEST_PATH" != tests/* ]]; then
    TEST_PATH="tests/$TEST_PATH"
fi
PYTEST_ARGS+=("$TEST_PATH")

# 运行测试
echo ""
echo "运行测试: pytest ${PYTEST_ARGS[*]}"
echo "---"

python -m pytest "${PYTEST_ARGS[@]}"

TEST_EXIT_CODE=$?

echo "---"

if [ $TEST_EXIT_CODE -eq 0 ]; then
    echo ""
    echo "✅ 所有测试通过！"
    
    if [ "$COVERAGE" = "true" ]; then
        echo ""
        echo "覆盖率报告已生成: htmlcov/index.html"
    fi
else
    echo ""
    echo "❌ 测试失败，退出码: $TEST_EXIT_CODE"
fi

exit $TEST_EXIT_CODE
