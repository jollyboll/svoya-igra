@echo off
cd /d "%~dp0"
where cloudflared >nul 2>nul
if errorlevel 1 (
  echo cloudflared was not found. Install it or place cloudflared.exe in this project folder.
  pause
  exit /b 1
)
cloudflared tunnel --url http://localhost:8000
pause
