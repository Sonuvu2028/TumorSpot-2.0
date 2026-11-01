@echo off
rem TumorSpot 2.0 - one-click start. Opens http://localhost:8000 in your browser.
cd /d "%~dp0"

if not exist "frontend\dist\index.html" (
    echo Building the web interface for the first time...
    pushd frontend
    call npm run build
    popd
)

start "" http://localhost:8000
cd backend
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
