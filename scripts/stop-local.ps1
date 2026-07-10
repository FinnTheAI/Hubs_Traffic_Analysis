$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$RunDir = Join-Path $ProjectRoot ".run"
$ExpectedPython = (Join-Path $ProjectRoot "backend\.venv\Scripts\python.exe")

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
