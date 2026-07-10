@echo off
cd /d "%~dp0"
title Hub Traffic Capture Supervisor
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\supervise-local.ps1" -Port 8010
echo.
echo Supervisor stopped. Press any key to close.
pause >nul
