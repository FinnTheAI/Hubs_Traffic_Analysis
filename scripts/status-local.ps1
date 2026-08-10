param([int]$Port = 8010)

[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$OutputEncoding = [Console]::OutputEncoding
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Python = Join-Path $ProjectRoot "backend\.venv\Scripts\python.exe"
$RuntimeCheck = Join-Path $ProjectRoot "backend\scripts\check_runtime.py"
$RunDir = Join-Path $ProjectRoot ".run"

Write-Host "=== Service health ==="
try {
  $Health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 4
  Write-Host "API: $($Health.status)  Worker: $($Health.worker.status)  Port: $Port"
  Write-Host "Worker heartbeat: $($Health.worker.updated_at)  Last error: $($Health.worker.last_cycle_error_type)"
  Write-Host "Disk free: $([math]::Round($Health.disk_free_bytes / 1GB, 1)) GB"
} catch {
  Write-Host "API: offline (http://127.0.0.1:$Port)" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "=== Map provider config (keys hidden) ==="
if (Test-Path -LiteralPath $Python) {
  $RuntimeJson = (& $Python $RuntimeCheck --no-browser) -join "`n"
  $Runtime = $RuntimeJson | ConvertFrom-Json
  Write-Host "AMap static: $($Runtime.amap_static_configured)  AMap live: $($Runtime.amap_live_configured)"
  Write-Host "Baidu Browser AK: $($Runtime.baidu_browser_ak_configured)  Browser: $($Runtime.baidu_browser_channel)"
} else {
  Write-Host "Backend virtual environment is missing." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "=== Project processes ==="
foreach ($Name in @("supervisor", "api", "worker", "keep-awake")) {
  $PidFile = Join-Path $RunDir "$Name.pid"
  if (-not (Test-Path -LiteralPath $PidFile)) {
    Write-Host "${Name}: not running"
    continue
  }
  $ProcessId = [int](Get-Content -LiteralPath $PidFile)
  $Running = [bool](Get-Process -Id $ProcessId -ErrorAction SilentlyContinue)
  $ProcessStatus = if ($Running) { "running PID $ProcessId" } else { "stopped (stale PID file)" }
  Write-Host "${Name}: $ProcessStatus"
}
Write-Host "Logs: $RunDir"
