$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "Initializing project..."
if (-not (Test-Path ".venv")) {
  python -m venv .venv
}
& ".\.venv\Scripts\python.exe" -m pip install -q -r service\requirements.txt

if (-not (Test-Path "node_modules")) {
  npm ci
}

& ".\.venv\Scripts\python.exe" -m scripts.gen_flows
& ".\.venv\Scripts\python.exe" -m service.seed --reset

Write-Host "Done. Start with:"
Write-Host "  .\scripts\start-service.ps1"
Write-Host "  .\scripts\start-nodered.ps1"
Write-Host "Then open http://127.0.0.1:1880/orders"
