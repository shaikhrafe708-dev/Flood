@echo off
REM One-click start: opens the app in your browser and runs the server.
cd /d "%~dp0"
if not exist venv\Scripts\activate.bat (
  echo Run setup.bat first.
  pause
  exit /b 1
)
call venv\Scripts\activate
start "" cmd /c "timeout /t 4 >nul & start http://127.0.0.1:8000/"
echo FloodWatch India is starting. Close this window to stop it.
uvicorn backend.app.main:app --port 8000
