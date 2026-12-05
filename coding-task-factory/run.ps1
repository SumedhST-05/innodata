<#
.SYNOPSIS
    Run and verify Coding Task Factory (Phase 1+).

.DESCRIPTION
    Supports running automated checks, starting local dev servers, or both.

.PARAMETER Mode
    "all"  - Run backend/frontend tests, build check, then start dev servers (default).
    "test" - Run backend tests, frontend tests, and frontend TypeScript/Vite build only.
    "dev"  - Start backend (port 8000) and frontend (port 5173) servers only.
#>
param(
    [ValidateSet("all", "test", "dev")]
    [string]$Mode = "all"
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $RootDir "backend"
$FrontendDir = Join-Path $RootDir "frontend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$VenvPytest = Join-Path $BackendDir ".venv\Scripts\pytest.exe"
$VenvUvicorn = Join-Path $BackendDir ".venv\Scripts\uvicorn.exe"

function Ensure-BackendSetup {
    if (-not (Test-Path $VenvPython)) {
        Write-Host "[setup] Creating backend virtual environment..." -ForegroundColor Cyan
        Push-Location $BackendDir
        try {
            python -m venv .venv
            & $VenvPython -m pip install --upgrade pip
            & (Join-Path $BackendDir ".venv\Scripts\pip.exe") install -r requirements.txt
        } finally {
            Pop-Location
        }
    }
}

function Ensure-FrontendSetup {
    if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
        Write-Host "[setup] Installing frontend npm dependencies..." -ForegroundColor Cyan
        Push-Location $FrontendDir
        try {
            npm install
            if ($LASTEXITCODE -ne 0) { throw "npm install failed." }
        } finally {
            Pop-Location
        }
    }
}

function Invoke-Checks {
    Write-Host "`n=== Running Backend Tests (Pytest) ===" -ForegroundColor Green
    Push-Location $BackendDir
    try {
        & $VenvPytest -v
        if ($LASTEXITCODE -ne 0) { throw "Backend tests failed." }
    } finally {
        Pop-Location
    }

    Write-Host "`n=== Running Frontend Tests (Vitest) ===" -ForegroundColor Green
    Push-Location $FrontendDir
    try {
        npm test
        if ($LASTEXITCODE -ne 0) { throw "Frontend tests failed." }

        Write-Host "`n=== Running Frontend Build Check (tsc + vite) ===" -ForegroundColor Green
        npm run build
        if ($LASTEXITCODE -ne 0) { throw "Frontend build failed." }
    } finally {
        Pop-Location
    }

    Write-Host "`nAll automated checks passed!" -ForegroundColor Green
}

function Start-DevServers {
    Write-Host "`n=== Starting Backend & Frontend Servers ===" -ForegroundColor Cyan

    $backendProc = Start-Process -FilePath $VenvUvicorn `
        -ArgumentList "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
        -WorkingDirectory $BackendDir `
        -PassThru `
        -NoNewWindow

    $frontendProc = Start-Process -FilePath "cmd.exe" `
        -ArgumentList "/c", "npm run dev -- --host 127.0.0.1 --port 5173" `
        -WorkingDirectory $FrontendDir `
        -PassThru `
        -NoNewWindow

    try {
        Start-Sleep -Seconds 3

        Write-Host "`nChecking backend health, repositories, and challenges APIs..." -ForegroundColor Cyan
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/health" -Method Get
        $repos = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/repositories" -Method Get
        $challenges = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/challenges" -Method Get
        Write-Host ("Backend status: {0} | DB: {1} ({2}) | Repos: {3} | Challenges: {4}" -f $health.status, $health.database.connected, $health.database.dialect, @($repos).Count, @($challenges).Count) -ForegroundColor Green

        Write-Host "`nServers are running:" -ForegroundColor Yellow
        Write-Host "  Frontend UI    : http://127.0.0.1:5173"
        Write-Host "  Backend API    : http://127.0.0.1:8000/api/v1/health"
        Write-Host "  Repos API      : http://127.0.0.1:8000/api/repositories"
        Write-Host "  Challenges API : http://127.0.0.1:8000/api/challenges"
        Write-Host "  API Docs       : http://127.0.0.1:8000/docs"
        Write-Host "`nPress Enter to stop both servers..." -ForegroundColor Yellow
        [void](Read-Host)
    } finally {
        Write-Host "`nStopping servers..." -ForegroundColor Cyan
        if ($frontendProc -and -not $frontendProc.HasExited) {
            taskkill /PID $frontendProc.Id /T /F | Out-Null
        }
        if ($backendProc -and -not $backendProc.HasExited) {
            taskkill /PID $backendProc.Id /T /F | Out-Null
        }
        Write-Host "Stopped." -ForegroundColor Green
    }
}

Ensure-BackendSetup
Ensure-FrontendSetup

switch ($Mode) {
    "test" { Invoke-Checks }
    "dev"  { Start-DevServers }
    "all"  {
        Invoke-Checks
        Start-DevServers
    }
}
