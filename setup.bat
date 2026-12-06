@echo off
setlocal
cd /d "%~dp0"
echo == Paper Cutout Studio setup ==
where ffmpeg >nul 2>&1 || (
  echo [!] FFmpeg is not on PATH. Install it with:   winget install Gyan.FFmpeg
  echo     then open a NEW terminal and run setup.bat again.
  exit /b 1
)
where uv >nul 2>&1
if %errorlevel%==0 (
  if not exist .venv\Scripts\python.exe uv venv --python 3.13 .venv
  uv pip install -q --python .venv\Scripts\python.exe -r requirements.txt
) else (
  if not exist .venv\Scripts\python.exe ( py -3 -m venv .venv || python -m venv .venv )
  .venv\Scripts\python.exe -m pip install --disable-pip-version-check -q -r requirements.txt
)
if errorlevel 1 (
  echo [!] Could not create .venv or install the packages. Is Python 3.10+ installed? See README_START_HERE.md.
  exit /b 1
)
.venv\Scripts\python.exe make_assets.py || exit /b 1
.venv\Scripts\python.exe -m papercut.verify --quick || exit /b 1
echo.
echo Setup OK.   run_ui.bat = WebUI    render.bat = render the sample    verify.bat = full end-to-end check
