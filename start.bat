@echo off
rem Double-click to start Web-Vector. Everything is done by scripts\launch.mjs.
cd /d "%~dp0"
where node >nul 2>nul
if errorlevel 1 (
  echo Node.js 20 or newer is required.  Install it with:  winget install -e --id OpenJS.NodeJS.LTS
  echo Then close this window and double-click start.bat again.
  pause
  exit /b 1
)
node scripts\launch.mjs start %*
if errorlevel 1 pause
