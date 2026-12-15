@echo off
setlocal
title QoL Tools - Push to GitHub
echo ============================================
echo       QoL Tools - Push to GitHub
echo ============================================
echo.
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Push-QoL-Tools-to-GitHub.ps1"
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" echo Push script ended with an error. Review the message above.
pause
exit /b %RC%
