$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

Push-Location (Join-Path $root "frontend")
try {
    npm.cmd install
    npm.cmd run build
} finally {
    Pop-Location
}

Write-Host "前端已构建到 frontend\dist" -ForegroundColor Green
