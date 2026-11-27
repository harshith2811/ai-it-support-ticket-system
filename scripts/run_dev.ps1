# Launch FastAPI Backend + Streamlit Frontend on Windows PowerShell
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Error "Virtual environment not found at $VenvPython. Create .venv and install requirements.txt first."
    exit 1
}

Write-Host "Starting FastAPI Backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
$backend = Start-Process -FilePath $VenvPython -ArgumentList "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "8000", "--reload" -WorkingDirectory $ProjectRoot -PassThru

Start-Sleep -Seconds 2
Write-Host "Starting Streamlit Frontend on http://127.0.0.1:8501 ..." -ForegroundColor Green
try {
    & $VenvPython -m streamlit run (Join-Path $ProjectRoot "frontend\app.py") --server.port 8501
}
finally {
    if ($backend -and -not $backend.HasExited) {
        Write-Host "Stopping FastAPI Backend..." -ForegroundColor Yellow
        Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
    }
}
