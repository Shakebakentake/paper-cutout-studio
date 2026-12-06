@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe ( call setup.bat || exit /b 1 )
echo Paper Cutout Studio is starting at http://localhost:8501  (close this window to stop it)
rem open the browser a few seconds after the server starts (ping = a sleep that works in every kind of console)
start "" /b cmd /c "ping -n 7 127.0.0.1 >nul & start http://localhost:8501"
.venv\Scripts\python.exe -m streamlit run app.py
