@echo off
setlocal
cd /d "%~dp0"
py -3 -V >nul 2>&1
if not errorlevel 1 (
    py -3 launch.py %*
) else (
    python --version >nul 2>&1
    if errorlevel 1 (
        echo Install 64-bit Python 3.12 from python.org and select Add Python to PATH.
        pause
        exit /b 1
    )
    python launch.py %*
)
if errorlevel 1 (
    echo Check the message above. Python 3.12 and an internet connection are recommended.
    pause
    exit /b 1
)
