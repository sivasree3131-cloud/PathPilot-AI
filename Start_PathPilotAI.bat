@echo off
setlocal
title PathPilot AI Launcher

set "ROOT=%~dp0"
set "BACKEND=%ROOT%backend"
set "FRONTEND=%ROOT%frontend"

if not exist "%BACKEND%\.venv\Scripts\python.exe" (
  echo ERROR: Backend virtual environment not found.
  echo Expected: %BACKEND%\.venv\Scripts\python.exe
  pause
  exit /b 1
)

if not exist "%FRONTEND%\package.json" (
  echo ERROR: Frontend folder not found.
  echo Expected: %FRONTEND%\package.json
  pause
  exit /b 1
)

where npm >nul 2>nul
if errorlevel 1 (
  echo ERROR: npm was not found. Install Node.js LTS, then reopen this file.
  pause
  exit /b 1
)

echo Starting PathPilot AI backend...
start "PathPilot AI - Backend" cmd /k "cd /d ""%BACKEND%"" && ""%BACKEND%\.venv\Scripts\python.exe"" -m uvicorn app.main:app --host 127.0.0.1 --port 8000"

echo Starting PathPilot AI frontend...
start "PathPilot AI - Frontend" cmd /k "cd /d ""%FRONTEND%"" && npm run dev -- --host 127.0.0.1"

echo Waiting for servers to initialize...
timeout /t 5 /nobreak >nul

echo Opening PathPilot AI...
start "" "http://127.0.0.1:5173/"

echo.
echo PathPilot AI launch commands have been started.
echo Keep both server windows open while using the app.
echo Backend health: http://127.0.0.1:8000/api/health
echo Frontend:       http://127.0.0.1:5173/
echo.
pause
