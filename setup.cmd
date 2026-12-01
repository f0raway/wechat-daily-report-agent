@echo off
chcp 65001 >nul 2>nul
setlocal
cd /d "%~dp0"

echo ==========================================================
echo   wechat-daily-report  /  one-click setup
echo.
echo   This script will:
echo     - check Python and create a private virtualenv
echo     - install dependencies
echo     - install this Skill into your WorkBuddy skills folder
echo     - prepare local-only files
echo     - register the key watchdog (ONE administrator prompt)
echo     - run a full health check
echo.
echo   It will NOT send any of your chat data anywhere.
echo ==========================================================
echo.

rem ---- locate a Python 3 interpreter -------------------------------------
set "PY="
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if "%PY%"=="" (
    where python >nul 2>nul
    if not errorlevel 1 set "PY=python"
)
if "%PY%"=="" (
    echo [ERROR] Python was not found on this computer.
    echo.
    echo Please install Python 3.10 or newer:
    echo     https://www.python.org/downloads/
    echo During installation, CHECK the box "Add python.exe to PATH",
    echo then double-click this file again.
    echo.
    echo Full step-by-step guide: docs\INSTALL.md  (section "Step 1")
    echo.
    pause
    exit /b 1
)

echo Using interpreter: %PY%
echo.

%PY% scripts\setup.py %*
set "RC=%errorlevel%"

echo.
echo ----------------------------------------------------------
echo   Setup finished (exit code %RC%).
echo   Please read NEXT_STEPS.md in this folder for the
echo   remaining 3 manual steps.
echo ----------------------------------------------------------
pause
exit /b %RC%
