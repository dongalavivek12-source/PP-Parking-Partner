@echo off
cd /d "%~dp0"
python --version >nul 2>&1
if errorlevel 1 (
  echo Python 3 is required. Install Python 3.10 or newer.
  pause
  exit /b 1
)
python server.py
pause
