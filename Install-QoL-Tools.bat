@echo off
setlocal
title QoL Tools Installer
echo ============================================
echo            QoL Tools Installer
echo ============================================
echo.
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-QoL-Tools.ps1"
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" echo Installer exited with code %RC%.
pause
exit /b %RC%
