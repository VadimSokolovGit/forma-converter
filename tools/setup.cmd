@echo off
cd /d "%~dp0.."
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1"
set "setupExitCode=%errorlevel%"
if not "%setupExitCode%"=="0" pause
exit /b %setupExitCode%
