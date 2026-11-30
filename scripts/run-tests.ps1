$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
New-Item -ItemType Directory -Force -Path "artifacts\tests" | Out-Null

$service = $null
$red = $null
try {
  $service = Start-Process -FilePath ".\.venv\Scripts\python.exe" `
    -ArgumentList "-m", "uvicorn", "service.app:app", "--host", "127.0.0.1", "--port", "8001", "--log-level", "warning" `
    -PassThru -WindowStyle Hidden

  $red = Start-Process -FilePath "node" `
    -ArgumentList ".\node_modules\node-red\red.js", "--userDir", ".\data\node-red", "--settings", ".\settings.js", ".\flows\orders.json" `
    -PassThru -WindowStyle Hidden

  $deadline = (Get-Date).AddSeconds(90)
  $ready = $false
  while ((Get-Date) -lt $deadline) {
    try {
      $health = (Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:8001/health" -TimeoutSec 3).StatusCode
      $page = (Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:1880/orders" -TimeoutSec 3).StatusCode
      if ($health -eq 200 -and $page -eq 200) { $ready = $true; break }
    } catch { }
    Start-Sleep -Seconds 2
  }
  if (-not $ready) { throw "Services did not become ready in time." }

  & ".\.venv\Scripts\python.exe" -m pytest -q -p no:cacheprovider 2>&1 |
    Tee-Object -FilePath "artifacts\tests\pytest.log"
  exit $LASTEXITCODE
}
finally {
  if ($red -and -not $red.HasExited) { Stop-Process -Id $red.Id -Force -ErrorAction SilentlyContinue }
  if ($service -and -not $service.HasExited) { Stop-Process -Id $service.Id -Force -ErrorAction SilentlyContinue }
}
