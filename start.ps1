# C3Bot PowerShell Launcher
$Host.UI.RawUI.WindowTitle = "C3Bot Server"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  C3Bot - ESP32 Desktop AI Bot Server" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

Set-Location $PSScriptRoot

if (-not (Test-Path ".env")) {
    Write-Host "[WARN] .env not found. Copying from .env.example..." -ForegroundColor Yellow
    Copy-Item ".env.example" ".env"
    Write-Host "[INFO] Please edit .env and add your API keys." -ForegroundColor Green
    Write-Host ""
}

if (-not (Test-Path "pc_app\.venv\Scripts\python.exe")) {
    Write-Host "[ERROR] Virtual environment not found!" -ForegroundColor Red
    Write-Host "        Run: python -m venv pc_app\.venv" -ForegroundColor Yellow
    Write-Host "        Then: pc_app\.venv\Scripts\python.exe -m pip install -r pc_app\requirements.txt" -ForegroundColor Yellow
    Read-Host "Press Enter to exit"
    exit 1
}

if (-not (Test-Path "logs")) { New-Item -ItemType Directory -Path "logs" | Out-Null }

Write-Host "[INFO] Starting C3Bot server..." -ForegroundColor Green
Write-Host "[INFO] Dashboard -> http://localhost:8000" -ForegroundColor Cyan
Write-Host "[INFO] Press Ctrl+C to stop." -ForegroundColor Gray
Write-Host ""

& "pc_app\.venv\Scripts\python.exe" -m pc_app.main
