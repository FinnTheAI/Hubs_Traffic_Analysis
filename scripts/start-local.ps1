param([int]$Port = 8000)

$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Backend = Join-Path $ProjectRoot "backend"
$Python = Join-Path $Backend ".venv\Scripts\python.exe"
$RunDir = Join-Path $ProjectRoot ".run"

if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot ".env"))) { throw "Missing .env in project root." }
if (-not (Test-Path -LiteralPath $Python)) { throw "Backend virtual environment is missing; follow README setup first." }
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) { throw "Port $Port is already in use. Run with -Port <another port>." }

Push-Location (Join-Path $ProjectRoot "frontend")
try { npm run build } finally { Pop-Location }
New-Item -ItemType Directory -Force -Path $RunDir | Out-Null

$Api = Start-Process -FilePath $Python -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$Port" -WorkingDirectory $Backend -WindowStyle Hidden -PassThru
$Worker = Start-Process -FilePath $Python -ArgumentList "scripts/run_worker.py" -WorkingDirectory $Backend -WindowStyle Hidden -PassThru
$KeepAwake = Start-Process -FilePath $Python -ArgumentList "scripts/keep_awake.py" -WorkingDirectory $ProjectRoot -WindowStyle Hidden -PassThru
Set-Content -LiteralPath (Join-Path $RunDir "api.pid") -Value $Api.Id
Set-Content -LiteralPath (Join-Path $RunDir "worker.pid") -Value $Worker.Id
Set-Content -LiteralPath (Join-Path $RunDir "keep-awake.pid") -Value $KeepAwake.Id
Write-Host "Services started at http://127.0.0.1:$Port (API PID $($Api.Id), Worker PID $($Worker.Id), Keep-awake PID $($KeepAwake.Id))."
