param([int]$Port = 8000)

[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$OutputEncoding = [Console]::OutputEncoding
$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Backend = Join-Path $ProjectRoot "backend"
$Python = Join-Path $Backend ".venv\Scripts\python.exe"
$RunDir = Join-Path $ProjectRoot ".run"

if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot ".env"))) { throw "Missing .env in project root." }
if (-not (Test-Path -LiteralPath $Python)) { throw "Backend virtual environment is missing; follow README setup first." }
$RuntimeCheck = Join-Path $Backend "scripts\check_runtime.py"
& $Python $RuntimeCheck
if ($LASTEXITCODE -ne 0) { throw "Capture runtime check failed. See the safe report above." }
New-Item -ItemType Directory -Force -Path $RunDir | Out-Null
foreach ($ProcessName in @("api", "worker", "keep-awake")) {
  $PidFile = Get-Item -LiteralPath (Join-Path $RunDir "$ProcessName.pid") -ErrorAction SilentlyContinue
  if (-not $PidFile) { continue }
  $ExistingId = [int](Get-Content -LiteralPath $PidFile.FullName)
  $Existing = Get-Process -Id $ExistingId -ErrorAction SilentlyContinue
  if ($Existing -and $Existing.Path -eq $Python) { throw "Project process $ExistingId is already running. Use stop-local.ps1 first." }
  Remove-Item -LiteralPath $PidFile.FullName -Force
}
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) { throw "Port $Port is already in use. Run with -Port <another port>." }

Push-Location (Join-Path $ProjectRoot "frontend")
try { npm run build } finally { Pop-Location }
$ApiOut = Join-Path $RunDir "api.out.log"
$ApiErr = Join-Path $RunDir "api.err.log"
$WorkerOut = Join-Path $RunDir "worker.out.log"
$WorkerErr = Join-Path $RunDir "worker.err.log"
$Api = Start-Process -FilePath $Python -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$Port", "--no-access-log" -WorkingDirectory $Backend -WindowStyle Hidden -RedirectStandardOutput $ApiOut -RedirectStandardError $ApiErr -PassThru
$Worker = Start-Process -FilePath $Python -ArgumentList "scripts/run_worker.py" -WorkingDirectory $Backend -WindowStyle Hidden -RedirectStandardOutput $WorkerOut -RedirectStandardError $WorkerErr -PassThru
$KeepAwake = Start-Process -FilePath $Python -ArgumentList "scripts/keep_awake.py" -WorkingDirectory $ProjectRoot -WindowStyle Hidden -PassThru
Set-Content -LiteralPath (Join-Path $RunDir "api.pid") -Value $Api.Id
Set-Content -LiteralPath (Join-Path $RunDir "worker.pid") -Value $Worker.Id
Set-Content -LiteralPath (Join-Path $RunDir "keep-awake.pid") -Value $KeepAwake.Id
$Ready = $false
for ($Attempt = 0; $Attempt -lt 30; $Attempt++) {
  Start-Sleep -Milliseconds 500
  if (-not (Get-Process -Id $Api.Id -ErrorAction SilentlyContinue)) { break }
  if (-not (Get-Process -Id $Worker.Id -ErrorAction SilentlyContinue)) { break }
  try {
    $Health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 2
    if ($Health.status -eq "ok" -and $Health.worker.status -eq "online") { $Ready = $true; break }
  } catch {}
}
if (-not $Ready) {
  foreach ($Process in @($Api, $Worker, $KeepAwake)) { Stop-Process -Id $Process.Id -ErrorAction SilentlyContinue }
  throw "Services failed readiness checks. Inspect .run log files."
}
Write-Host "Services started at http://127.0.0.1:$Port (API PID $($Api.Id), Worker PID $($Worker.Id), Keep-awake PID $($KeepAwake.Id))."
Write-Host "AMap and Baidu tasks share this Worker; closing the browser does not stop capture."
