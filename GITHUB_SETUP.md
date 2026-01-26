# GitHub 仓库创建和推送指南

## 步骤 1: 在 GitHub 上创建仓库

1. 登录 [GitHub](https://github.com)
2. 点击右上角的 **+** 按钮，选择 **New repository**
3. 填写仓库信息：
   - **Repository name**: `api-gateway-mcp` (或你喜欢的名称)
   - **Description**: `OpenAPI-MCP-Gateway - API Gateway for LLM (Claude/Cursor)`
   - **Visibility**: 选择 Public 或 Private
   - **⚠️ 重要**: 不要勾选 "Initialize this repository with a README"（因为本地已有代码）
4. 点击 **Create repository**

## 步骤 2: 准备本地代码

### 2.1 检查并提交所有更改

```powershell
# 查看当前状态
git status

# 添加所有更改（包括新文件和修改的文件）
git add .

# 提交更改
git commit -m "Initial commit: Prepare for GitHub release

- Add LICENSE (MIT)
- Update README.md with GitHub style
- Clean up and organize documents
- Move test scripts to tests/ directory
- Remove sensitive information from docker-compose.yml
- Add .env.example configuration template"
```

### 2.2 检查敏感信息

确保以下文件已正确处理：
- ✅ `docker-compose.yml` - 已移除硬编码的敏感信息
- ✅ `.env` - 已在 `.gitignore` 中（不会被提交）
- ✅ `data/api_gateway.db` - 已在 `.gitignore` 中

## 步骤 3: 添加远程仓库并推送

### 3.1 添加远程仓库

```powershell
# 替换 <your-username> 和 <repository-name> 为实际值
git remote add origin https://github.com/<your-username>/<repository-name>.git

# 例如：
# git remote add origin https://github.com/yourusername/api-gateway-mcp.git
```

### 3.2 推送代码

```powershell
# 首次推送（设置上游分支）
git push -u origin master

# 如果 GitHub 默认分支是 main，使用：
# git branch -M main
# git push -u origin main
```

## 步骤 4: 验证推送

1. 访问你的 GitHub 仓库页面
2. 确认所有文件都已上传
3. 检查 README.md 是否正确显示

## 常见问题

### 问题 1: 认证失败

如果遇到认证问题，可以使用：

**方式一：使用 Personal Access Token**
1. GitHub Settings → Developer settings → Personal access tokens → Tokens (classic)
2. 生成新 token，勾选 `repo` 权限
3. 使用 token 作为密码

**方式二：使用 SSH**
```powershell
# 生成 SSH 密钥（如果还没有）
ssh-keygen -t ed25519 -C "your_email@example.com"

# 添加 SSH 密钥到 GitHub
# 复制 ~/.ssh/id_ed25519.pub 内容到 GitHub Settings → SSH and GPG keys

# 使用 SSH URL 添加远程仓库
git remote set-url origin git@github.com:<your-username>/<repository-name>.git
```

### 问题 2: 分支名称不匹配

如果 GitHub 默认分支是 `main`，而本地是 `master`：

```powershell
# 重命名本地分支
git branch -M main

# 推送
git push -u origin main
```

### 问题 3: 需要强制推送（不推荐）

如果远程仓库已有内容需要覆盖（谨慎使用）：

```powershell
git push -u origin master --force
```

## 后续操作

### 创建 Release

1. 在 GitHub 仓库页面，点击 **Releases** → **Create a new release**
2. 填写版本信息：
   - **Tag version**: `v1.0.0`
   - **Release title**: `v1.0.0 - Initial Release`
   - **Description**: 描述本次发布的内容
3. 点击 **Publish release**

### 添加 GitHub Actions（可选）

可以添加 CI/CD 工作流，自动运行测试：

创建 `.github/workflows/test.yml`:

```yaml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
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

## 快速命令总结

```powershell
# 1. 添加所有更改
git add .

# 2. 提交更改
git commit -m "Initial commit: Prepare for GitHub release"

# 3. 添加远程仓库（替换为你的仓库地址）
git remote add origin https://github.com/<your-username>/<repository-name>.git

# 4. 推送代码
git push -u origin master
```

完成！🎉
