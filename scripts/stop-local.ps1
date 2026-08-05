$SkipSupervisor = $args -contains "-SkipSupervisor"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$OutputEncoding = [Console]::OutputEncoding
$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$RunDir = Join-Path $ProjectRoot ".run"
$ExpectedPython = (Join-Path $ProjectRoot "backend\.venv\Scripts\python.exe")

if (-not $SkipSupervisor) {
  $SupervisorPidFile = Join-Path $RunDir "supervisor.pid"
  if (Test-Path -LiteralPath $SupervisorPidFile) {
    $SupervisorId = [int](Get-Content -LiteralPath $SupervisorPidFile)
    $Supervisor = Get-CimInstance Win32_Process -Filter "ProcessId=$SupervisorId" -ErrorAction SilentlyContinue
    if ($Supervisor -and $Supervisor.CommandLine -like "*supervise-local.ps1*") {
      Stop-Process -Id $SupervisorId -ErrorAction SilentlyContinue
      Write-Host "supervisor stopped (PID $SupervisorId)."
    }
    Remove-Item -LiteralPath $SupervisorPidFile -Force
  }
}

foreach ($Name in @("api", "worker", "keep-awake")) {
  $PidFile = Join-Path $RunDir "$Name.pid"
  if (-not (Test-Path -LiteralPath $PidFile)) { continue }
  $ProcessId = [int](Get-Content -LiteralPath $PidFile)
  $Process = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
  if ($Process -and $Process.Path -eq $ExpectedPython) {
    Stop-Process -Id $ProcessId
    Write-Host "$Name stopped (PID $ProcessId)."
  }
  Remove-Item -LiteralPath $PidFile -Force
}
$StatusPath = Join-Path $RunDir "supervisor-status.json"
if (Test-Path -LiteralPath $StatusPath) { Remove-Item -LiteralPath $StatusPath -Force }
