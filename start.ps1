<#
.SYNOPSIS
    Start script for the Credit Card Risk Workbench (local demonstration only).
#>
$ErrorActionPreference = "Stop"
$VenvPython = "C:\venvs\credit-tracker\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Host "ERROR: Virtual environment not found at C:\venvs\credit-tracker." -ForegroundColor Red
    Write-Host 'Create it with: & "C:\Users\hp\anaconda3\python.exe" -m venv C:\venvs\credit-tracker'
    exit 1
}

if (-not (Test-Path ".env")) {
    Write-Host "ERROR: .env file not found. Copy .env.example to .env and fill in your MySQL credentials." -ForegroundColor Red
    exit 1
}

foreach ($f in @("credit_default_model.joblib", "feature_columns.json", "model_info.json")) {
    if (-not (Test-Path $f)) {
        Write-Host "ERROR: Missing required model file '$f'." -ForegroundColor Red
        exit 1
    }
}

Write-Host "Checking MySQL database connection..." -ForegroundColor Cyan
& $VenvPython -c "from app.db import check_db_connection; ok, msg = check_db_connection(); print(msg); raise SystemExit(0 if ok else 1)"
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Cannot connect to MySQL. Ensure MySQL is running and .env is valid." -ForegroundColor Red
    exit 1
}

Write-Host "Starting FastAPI server on http://127.0.0.1:8000 ..." -ForegroundColor Green
& $VenvPython -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
