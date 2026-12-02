@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" -Mode coppelia -OpenReport %*
set "result=%errorlevel%"
if not "%result%"=="0" pause
exit /b %result%
