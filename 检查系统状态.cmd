@echo off
cd /d "%~dp0"
echo === API and Worker ===
curl.exe -sS http://127.0.0.1:8010/api/health
echo.
echo.
echo === 2026-07-11 Capture Task ===
backend\.venv\Scripts\python.exe backend\scripts\preflight.py --date 2026-07-11 --expected-items 490
echo.
pause
