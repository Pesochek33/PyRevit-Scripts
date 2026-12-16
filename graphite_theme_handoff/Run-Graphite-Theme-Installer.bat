@echo off
setlocal EnableExtensions

rem QoL Tools Graphite Theme installer launcher.
rem Default extension path matches the current PyRevit-Scripts installation.
rem You may pass a different extension root as the first argument.

set "SCRIPT_DIR=%~dp0"
set "PS1=%SCRIPT_DIR%Apply-Graphite-Theme.ps1"
set "EXTENSION_ROOT=D:\pyRevitExtensions\PyRevit-Scripts.extension"

if not "%~1"=="" set "EXTENSION_ROOT=%~1"

if not exist "%PS1%" (
    echo ERROR: Apply-Graphite-Theme.ps1 was not found.
    echo Expected location:
    echo   "%PS1%"
    echo.
    echo Extract the complete package before running this file.
    echo.
    pause
    exit /b 1
)

:CHECK_EXTENSION
if exist "%EXTENSION_ROOT%\QoL Tools.Tab\." if exist "%EXTENSION_ROOT%\lib\." goto RUN_INSTALLER

echo.
echo Could not find a valid QoL Tools extension at:
echo   "%EXTENSION_ROOT%"
echo.
echo Expected both folders:
echo   QoL Tools.Tab
echo   lib
echo.
set "EXTENSION_ROOT="
set /p "EXTENSION_ROOT=Enter the full path to your .extension folder: "
if not defined EXTENSION_ROOT (
    echo No extension path was provided. Installation cancelled.
    echo.
    pause
    exit /b 1
)
goto CHECK_EXTENSION

:RUN_INSTALLER
echo.
echo ============================================================
echo            QoL Tools - Graphite Theme Installer
echo ============================================================
echo Installer: "%PS1%"
echo Extension: "%EXTENSION_ROOT%"
echo.
echo Launching the PowerShell installer...
echo.

pushd "%SCRIPT_DIR%" >nul
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%PS1%" -ExtensionRoot "%EXTENSION_ROOT%"
set "INSTALL_EXIT=%ERRORLEVEL%"
popd >nul

echo.
if "%INSTALL_EXIT%"=="0" (
    echo Installer finished successfully.
    echo Review the reported changed files with git diff before committing.
) else (
    echo Installer failed with exit code %INSTALL_EXIT%.
    echo No GitHub changes were made. Review the error above.
)
echo.
pause
exit /b %INSTALL_EXIT%
