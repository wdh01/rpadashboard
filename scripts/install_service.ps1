param(
    [string]$ServiceName = "RpaPortal",
    [int]$Port = 8080
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$backend = Join-Path $root "backend"
$logs = Join-Path $root "logs"

if (-not (Test-Path $python)) {
    throw "未找到虚拟环境 $python"
}

$nssm = Get-Command nssm -ErrorAction SilentlyContinue
if (-not $nssm) {
    Write-Host "未找到 nssm。请先下载 NSSM 并加入 PATH，或使用任务计划程序运行 scripts\start.ps1。" -ForegroundColor Yellow
    Write-Host "下载地址：https://nssm.cc/download"
    exit 1
}

New-Item -ItemType Directory -Force -Path $logs | Out-Null

& $nssm.Source install $ServiceName $python "-m uvicorn app.main:app --host 0.0.0.0 --port $Port"
& $nssm.Source set $ServiceName AppDirectory $backend
& $nssm.Source set $ServiceName AppStdout (Join-Path $logs "service.out.log")
& $nssm.Source set $ServiceName AppStderr (Join-Path $logs "service.err.log")
& $nssm.Source set $ServiceName AppRotateFiles 1
& $nssm.Source set $ServiceName AppRotateOnline 1
& $nssm.Source set $ServiceName AppRotateBytes 10485760
& $nssm.Source set $ServiceName Start SERVICE_AUTO_START
& $nssm.Source start $ServiceName

Write-Host "服务 $ServiceName 已安装并启动。访问 http://<本机内网IP>:$Port" -ForegroundColor Green
Write-Host "卸载服务：nssm remove $ServiceName confirm"
