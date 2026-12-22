# One-click local launch for DataCenter IQ Complete MVP (Phases 0-7)
# Unpack into: C:\Users\nikhi\Desktop\Data Center - Process Enginner
$ErrorActionPreference = "Stop"

Set-Location "$PSScriptRoot\backend"

if (-not (Test-Path ".venv")) {
    Write-Host "Creating Python virtual environment..." -ForegroundColor Cyan
    python -m venv .venv
}

Write-Host "Installing dependencies..." -ForegroundColor Cyan
& ".\.venv\Scripts\Activate.ps1"
python -m pip install --upgrade pip
pip install -e ".[dev]"

Write-Host "`nRunning full DataCenter IQ test suite (Phases 0-7)..." -ForegroundColor Cyan
pytest -v

Write-Host "`nLaunching DataCenter IQ Enterprise Dashboard at http://127.0.0.1:8000 ..." -ForegroundColor Green
Start-Process "http://127.0.0.1:8000"
uvicorn app.main:app --reload --port 8000
