@echo off
REM One-click start for Windows: creates the virtual environment, installs packages, starts the server.
cd /d %~dp0
if not exist venv (python -m venv venv)
call venv\Scripts\activate
pip install -r backend\requirements.txt
start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:8000"
python -m uvicorn backend.main:app --reload
