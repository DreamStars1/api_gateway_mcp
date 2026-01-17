#!/bin/bash
# Bash 脚本：设置本地虚拟环境（Linux/Mac）
# 用法: ./setup_venv.sh

echo "=== 设置本地开发环境 ==="

# 检查 Python 版本
echo ""
echo "检查 Python 版本..."
if ! command -v python3 &> /dev/null; then
    echo "错误: 未找到 Python3，请先安装 Python 3.11+"
    exit 1
fi
python3 --version

# 创建虚拟环境
echo ""
echo "创建虚拟环境..."
if [ -d "venv" ]; then
    echo "虚拟环境已存在，跳过创建"
else
    python3 -m venv venv
    echo "虚拟环境创建成功"
fi

# 激活虚拟环境
echo ""
echo "激活虚拟环境..."
source venv/bin/activate

# 升级 pip
echo ""
echo "升级 pip..."
pip install --upgrade pip

# 安装依赖
echo ""
echo "安装项目依赖..."
pip install -r requirements.txt

echo ""
echo "=== 环境设置完成 ==="
echo ""
echo "下一步:"
echo "1. 激活虚拟环境: source venv/bin/activate"
echo "2. 复制 .env.example 为 .env 并配置"
echo "3. 将 Swagger 文档放入 data/api_docs.json"
echo "4. 运行应用: python -m app.main"
