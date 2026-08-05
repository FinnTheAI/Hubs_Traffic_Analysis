@echo off
chcp 65001 >nul
cd /d "%~dp0"
title AMap and Baidu Traffic Capture Supervisor
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\supervise-local.ps1" -Port 8010
echo.
echo Supervisor stopped. Press any key to close.
pause >nul
