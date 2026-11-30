@echo off
rem ---------------------------------------------------------------------------
rem  Install the background key watchdog. ONE administrator prompt, ever.
rem
rem  After this the watchdog starts with Windows and keeps the WeChat database
rem  keys fresh, so wechat_cli.py never needs elevation again.
rem
rem  Usage:  double-click this file, or
rem          install-daemon.cmd ["C:\full\path\to\python.exe"]
rem ---------------------------------------------------------------------------
setlocal
cd /d "%~dp0"

set "PY=%~1"
if "%PY%"=="" set "PY=python"

rem Elevated check via the High Integrity SID (locale independent).
whoami /groups 2>nul | findstr /c:"S-1-16-12288" >nul
if errorlevel 1 (
    echo Requesting administrator rights...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -ArgumentList '%PY%' -Verb RunAs"
    exit /b
)

echo.
echo Interpreter check:
"%PY%" -c "import sys, Crypto; print('  ' + sys.executable)"
if errorlevel 1 (
    echo.
    echo [ERROR] This Python cannot import pycryptodome.
    echo         Pass the right interpreter, e.g.:
    echo         install-daemon.cmd "C:\Path\To\python.exe"
    echo.
    pause
    exit /b 1
)

echo.
echo Registering the logon task (highest privileges, no window)...
"%PY%" "%~dp0wechat_cli.py" service install --wait 40
set "RC=%errorlevel%"

echo.
if "%RC%"=="0" (
    echo [OK] Watchdog installed and started. It will also start with Windows.
) else (
    echo [FAILED] install returned %RC%, see the messages above.
)
echo Log file: %~dp0daemon.log
echo.
pause
