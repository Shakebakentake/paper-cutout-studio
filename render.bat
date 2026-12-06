@echo off
rem render.bat                                   -> renders the sample episode
rem render.bat episodes\a.json episodes\b.json   -> batch
rem render.bat episodes\*.json --format both     -> every episode as Short + landscape
cd /d "%~dp0"
if "%~1"=="" ( .venv\Scripts\python.exe -m papercut.render episodes\cloud_scandal.json ) else ( .venv\Scripts\python.exe -m papercut.render %* )
