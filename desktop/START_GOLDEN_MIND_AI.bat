@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo Creating Python virtual environment...
  py -3.12 -m venv .venv
  if errorlevel 1 goto error
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto error
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto error
if not exist ".env" (
  copy "desktop\.env.windows.example" ".env" >nul
  echo.
  echo .env created from .env.example.
  echo Edit .env and set GMAI_JWT_SECRET, GMAI_ADMIN_USERNAME and GMAI_ADMIN_PASSWORD.
  echo Keep TRADING_MODE=PAPER and RUN_TRADING_WORKER=false.
  notepad ".env"
  echo After saving .env, run START_GOLDEN_MIND_AI.bat again.
  pause
  exit /b 0
)
".venv\Scripts\python.exe" "desktop\windows_launcher.py"
exit /b 0
:error
echo Setup failed. Install Python 3.12 (64-bit) and try again.
pause
exit /b 1
