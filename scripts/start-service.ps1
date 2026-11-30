param(
  [int]$Port = 8001
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".venv")) {
  Write-Host "Creating virtual environment..."
  python -m venv .venv
  & ".\.venv\Scripts\python.exe" -m pip install -q -r service\requirements.txt
}

& ".\.venv\Scripts\python.exe" -m service.seed

Write-Host "Starting inventory service on http://127.0.0.1:$Port ..."
& ".\.venv\Scripts\python.exe" -m uvicorn service.app:app --host 127.0.0.1 --port $Port
