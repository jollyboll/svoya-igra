@echo off
cd /d "%~dp0"
if not exist .venv (
  py -3 -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
set GAME_BASE_URL=http://localhost:8000
REM Set this to your GitHub Pages URL, including repository path if any.
set CLIENT_BASE_URL=https://YOUR-USERNAME.github.io/YOUR-REPOSITORY
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
pause
