param(
  [int]$Port = 1880,
  [string]$Flows = ".\flows\orders.json"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path "node_modules")) {
  Write-Host "Installing node dependencies (npm ci)..."
  npm ci
}

$env:RED_HOST = "127.0.0.1"
$env:RED_PORT = "$Port"
Write-Host "Starting Node-RED on http://127.0.0.1:$Port/orders (flows: $Flows)"
node .\node_modules\node-red\red.js --userDir .\data\node-red --settings .\settings.js $Flows
