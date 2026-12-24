<#
.SYNOPSIS
  Starts KASAZMI TECH (FastAPI backend + React/Vite frontend) locally on Windows.
.DESCRIPTION
  Checks Python virtualenv, Node.js/npm.cmd, applies SQLite migrations safely,
  and launches backend and frontend in separate PowerShell windows.
  Never prints or stores secrets.
#>

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $ProjectRoot "backend"
$FrontendDir = Join-Path $ProjectRoot "frontend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"

Write-Host "=== KASAZMI TECH - Local Zero-Budget Startup ===" -ForegroundColor Cyan

# 1. Check Python virtual environment
if (-not (Test-Path $VenvPython)) {
    Write-Host "[ERROR] Backend virtual environment not found at: $VenvPython" -ForegroundColor Red
    Write-Host "Create it first:" -ForegroundColor Yellow
    Write-Host "  cd backend"
    Write-Host "  python -m venv .venv"
    Write-Host "  .\.venv\Scripts\python.exe -m pip install -e `".[dev]`""
    exit 1
}

# 2. Check Node.js & npm.cmd
if (-not (Get-Command "npm.cmd" -ErrorAction SilentlyContinue)) {
    Write-Host "[ERROR] npm.cmd was not found on PATH. Install Node.js 20+ LTS from https://nodejs.org/" -ForegroundColor Red
    exit 1
}

# 3. Check frontend dependencies
if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
    Write-Host "[ERROR] frontend/node_modules is missing. Run 'cd frontend; npm.cmd install' first." -ForegroundColor Red
    exit 1
}

# 4. Create default .env files from .env.example if absent (never overwrites existing files!)
if (-not (Test-Path (Join-Path $BackendDir ".env"))) {
    Copy-Item (Join-Path $BackendDir ".env.example") (Join-Path $BackendDir ".env")
    Write-Host "[INFO] Created backend/.env from backend/.env.example" -ForegroundColor Green
}
if (-not (Test-Path (Join-Path $FrontendDir ".env"))) {
    Copy-Item (Join-Path $FrontendDir ".env.example") (Join-Path $FrontendDir ".env")
    Write-Host "[INFO] Created frontend/.env from frontend/.env.example" -ForegroundColor Green
}

# 5. Apply SQLite database migrations cleanly
Write-Host "[INFO] Verifying SQLite schema & Alembic migrations..." -ForegroundColor Cyan
Push-Location $BackendDir
try {
    & $VenvPython -m app.db.init_db
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Database migration failed. Check backend/.env DATABASE_URL and permissions." -ForegroundColor Red
        exit 1
    }
} finally {
    Pop-Location
}

# 6. Start FastAPI backend window
Write-Host "[INFO] Starting FastAPI backend on http://127.0.0.1:8000 ..." -ForegroundColor Green
Start-Process powershell.exe -ArgumentList @(
    "-NoExit",
    "-Command",
    "Set-Location '$BackendDir'; & '$VenvPython' -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"
) | Out-Null

# 7. Start React + Vite frontend window
Write-Host "[INFO] Starting React frontend on http://127.0.0.1:5173 ..." -ForegroundColor Green
Start-Process powershell.exe -ArgumentList @(
    "-NoExit",
    "-Command",
    "Set-Location '$FrontendDir'; npm.cmd run dev -- --host 127.0.0.1 --port 5173"
) | Out-Null

Write-Host ""
Write-Host "Both services launched in separate PowerShell windows:" -ForegroundColor Cyan
Write-Host "  Frontend App : http://127.0.0.1:5173/" -ForegroundColor White
Write-Host "  API Docs     : http://127.0.0.1:8000/docs" -ForegroundColor White
Write-Host "  Health Check : http://127.0.0.1:8000/api/v1/health" -ForegroundColor White
Write-Host ""
Write-Host "To stop the app, press Ctrl+C in each opened PowerShell window." -ForegroundColor Gray
