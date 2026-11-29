@echo off
title C3Bot Server
echo ========================================
echo   C3Bot - ESP32 Desktop AI Bot Server
echo ========================================
echo.

cd /d "%~dp0"

if not exist ".env" (
    echo [WARN] .env not found. Copying from .env.example ...
    copy .env.example .env
    echo [INFO] Please edit .env and add your API keys.
    echo.
)

if not exist "pc_app\.venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found!
    echo         Run:  python -m venv pc_app\.venv
    echo         Then: pc_app\.venv\Scripts\python.exe -m pip install -r pc_app\requirements.txt
    pause
    exit /b 1
)

if not exist "logs" mkdir logs

echo [INFO] Starting C3Bot server...
echo [INFO] Dashboard: http://localhost:8000
echo [INFO] Press Ctrl+C to stop.
echo.

pc_app\.venv\Scripts\python.exe -m pc_app.main
pause
