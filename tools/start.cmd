@echo off
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  call "%~dp0setup.cmd"
  if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" "src\backend\run.py" %*
if errorlevel 1 pause
