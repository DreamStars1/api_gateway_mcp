# 本地质量门禁：Ruff + Mypy + Pytest + 文档字符串 TODO 生成
# 用法: .\scripts\check_dev.ps1 [-SkipMypy] [-DocstringStrict] [-TestPath tests]
# -DocstringStrict：docstring 待办非空时失败（默认可不传，仅生成 Markdown）

param(
    [switch]$SkipMypy,
    [switch]$DocstringStrict,
    [string]$TestPath = "tests"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

function Write-Step($msg) {
    Write-Host "`n=== $msg ===" -ForegroundColor Cyan
}

Write-Step "Ruff check"
python -m ruff check app scripts tests
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Step "Ruff format (check only)"
python -m ruff format --check app scripts tests
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if (-not $SkipMypy) {
    Write-Step "Mypy (app package; see pyproject.toml)"
    python -m mypy app
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Step "Pytest ($TestPath)"
python -m pytest $TestPath -q --tb=line
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Step "Docstring TODO generator"
if ($DocstringStrict) {
    python scripts/generate_docstring_todo.py --strict
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} else {
    python scripts/generate_docstring_todo.py
}

Write-Host ""
Write-Host "All checks passed." -ForegroundColor Green
