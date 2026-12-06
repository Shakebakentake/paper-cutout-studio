@echo off
rem Runs every module self-test, renders the sample in both formats and inspects the MP4s with ffprobe.
cd /d "%~dp0"
.venv\Scripts\python.exe -m papercut.verify %*
