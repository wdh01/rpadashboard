param(
    [int]$Port = 8080
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    throw "未找到虚拟环境 $python，请先执行：python -m venv .venv 并安装 backend\requirements.txt"
}

Set-Location (Join-Path $root "backend")
Write-Host "RPA 流程中心启动中：http://0.0.0.0:$Port"
& $python -m uvicorn app.main:app --host 0.0.0.0 --port $Port
