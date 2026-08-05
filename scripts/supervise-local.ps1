param([int]$Port = 8010)

[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$OutputEncoding = [Console]::OutputEncoding
$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$RunDir = Join-Path $ProjectRoot ".run"
$StatusPath = Join-Path $RunDir "supervisor-status.json"
$SupervisorPidPath = Join-Path $RunDir "supervisor.pid"
$LogPath = Join-Path $RunDir "supervisor.log"
$StartScript = Join-Path $PSScriptRoot "start-local.ps1"
$StopScript = Join-Path $PSScriptRoot "stop-local.ps1"
$RestartCount = 0

function Write-MonitorLog([string]$Message) {
  $Line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $Message"
  Add-Content -LiteralPath $LogPath -Value $Line -Encoding UTF8
  Write-Host $Line
}

function Test-ProjectProcess([string]$Name) {
  $PidFile = Join-Path $RunDir "$Name.pid"
  if (-not (Test-Path -LiteralPath $PidFile)) { return $false }
  $ProcessId = [int](Get-Content -LiteralPath $PidFile)
  return [bool](Get-Process -Id $ProcessId -ErrorAction SilentlyContinue)
}

function Start-ProjectServices {
  & $StartScript -Port $Port
}

function Restart-ProjectServices([string]$Reason) {
  $script:RestartCount += 1
  Write-MonitorLog "Restarting services: $Reason"
  & $StopScript -SkipSupervisor
  Start-ProjectServices
}

New-Item -ItemType Directory -Force -Path $RunDir | Out-Null
if (Test-Path -LiteralPath $SupervisorPidPath) {
  $ExistingSupervisorId = [int](Get-Content -LiteralPath $SupervisorPidPath)
  $ExistingSupervisor = Get-CimInstance Win32_Process -Filter "ProcessId=$ExistingSupervisorId" -ErrorAction SilentlyContinue
  if ($ExistingSupervisor -and $ExistingSupervisorId -ne $PID -and $ExistingSupervisor.CommandLine -like "*supervise-local.ps1*") {
    throw "A project supervisor is already running (PID $ExistingSupervisorId)."
  }
}
Set-Content -LiteralPath $SupervisorPidPath -Value $PID
try {
  $InitialHealth = $null
  try { $InitialHealth = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 3 } catch {}
  if (-not $InitialHealth -or $InitialHealth.status -ne "ok" -or $InitialHealth.worker.status -ne "online") {
    & $StopScript -SkipSupervisor
    Start-ProjectServices
  }
  Write-MonitorLog "Supervisor active on port $Port. Keep this window open."

  while ($true) {
    $Health = $null
    $Reason = $null
    if (-not (Test-ProjectProcess "api")) { $Reason = "API process exited" }
    elseif (-not (Test-ProjectProcess "worker")) { $Reason = "Worker process exited" }
    elseif (-not (Test-ProjectProcess "keep-awake")) { $Reason = "Keep-awake process exited" }
    else {
      try { $Health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 3 }
      catch { $Reason = "Health endpoint unavailable" }
      if ($Health -and $Health.status -ne "ok") { $Reason = "Health status is $($Health.status)" }
      if ($Health -and $Health.worker.status -ne "online") { $Reason = "Worker status is $($Health.worker.status)" }
    }
    if ($Reason) {
      Restart-ProjectServices $Reason
      $Health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 5
    }

    $Status = [ordered]@{
      updated_at = (Get-Date).ToString("o")
      status = "online"
      port = $Port
      restart_count = $RestartCount
      api = $Health.status
      worker = $Health.worker.status
      worker_updated_at = $Health.worker.updated_at
      worker_last_error = $Health.worker.last_cycle_error_type
      disk_free_bytes = $Health.disk_free_bytes
      amap_configured = $Health.static_maps_configured
      baidu_configured = $Health.baidu_map_configured
    } | ConvertTo-Json
    $TemporaryStatus = "$StatusPath.tmp"
    Set-Content -LiteralPath $TemporaryStatus -Value $Status -Encoding UTF8
    Move-Item -LiteralPath $TemporaryStatus -Destination $StatusPath -Force
    Start-Sleep -Seconds 10
  }
} finally {
  Write-MonitorLog "Supervisor stopping."
  & $StopScript -SkipSupervisor
  if ((Test-Path -LiteralPath $SupervisorPidPath) -and [int](Get-Content -LiteralPath $SupervisorPidPath) -eq $PID) {
    Remove-Item -LiteralPath $SupervisorPidPath -Force
  }
}
