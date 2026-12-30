@echo off
setlocal
cd /d "%~dp0"
if not exist "clip-studio\.venv\Scripts\python.exe" (
  py -3 -m venv clip-studio\.venv
  if errorlevel 1 python -m venv clip-studio\.venv
  clip-studio\.venv\Scripts\python.exe -m pip install -r clip-studio\requirements.txt
)
clip-studio\.venv\Scripts\python.exe -m pip install "rea-video @ git+https://github.com/JuneYaooo/rea-video.git"
if errorlevel 1 exit /b 1
npm install --global sculta-3d
