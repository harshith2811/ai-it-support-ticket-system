# Launch FastAPI Backend + Two Separate Browser Windows (Employee Portal & IT Support Console)
param(
    [int]$Port = 8010
)

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Error "Virtual environment not found at $VenvPython."
    exit 1
}

$EmployeeUrl = "http://127.0.0.1:$Port/employee"
$AdminUrl = "http://127.0.0.1:$Port/admin"

Write-Host "Starting FastAPI real-time server on http://127.0.0.1:$Port ..." -ForegroundColor Cyan
$backend = Start-Process -FilePath $VenvPython -ArgumentList "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "$Port" -WorkingDirectory $ProjectRoot -PassThru

Start-Sleep -Seconds 3

$edge = Get-Command "msedge.exe" -ErrorAction SilentlyContinue
$chrome = Get-Command "chrome.exe" -ErrorAction SilentlyContinue

if ($edge) {
    Start-Process "msedge.exe" "--new-window $EmployeeUrl"
    Start-Process "msedge.exe" "--new-window $AdminUrl"
} elseif ($chrome) {
    Start-Process "chrome.exe" "--new-window $EmployeeUrl"
    Start-Process "chrome.exe" "--new-window $AdminUrl"
} else {
    Start-Process $EmployeeUrl
    Start-Process $AdminUrl
}

Write-Host "Opened Employee Portal: $EmployeeUrl" -ForegroundColor Green
Write-Host "Opened IT Support Admin: $AdminUrl" -ForegroundColor Yellow
Write-Host "Press Ctrl+C to stop the backend server." -ForegroundColor Gray

try {
    Wait-Process -Id $backend.Id
}
finally {
    if ($backend -and -not $backend.HasExited) {
        Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
    }
}
