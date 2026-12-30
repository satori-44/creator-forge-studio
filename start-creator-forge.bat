@echo off
setlocal
cd /d "%~dp0"
set "PYTHONPATH=%~dp0"

if not exist "clip-studio\.venv\Scripts\python.exe" (
  py -3 -m venv clip-studio\.venv
  if errorlevel 1 python -m venv clip-studio\.venv
  clip-studio\.venv\Scripts\python.exe -m pip install -r clip-studio\requirements.txt
)

REM Download Kokoro TTS model weights on first run (not stored in git)
if not exist "clip-studio\models\kokoro\onnx\model_quantized.onnx" (
  clip-studio\.venv\Scripts\python.exe clip-studio\download_kokoro.py
)
if not exist "clip-studio\models\kokoro\voices-v1.0.bin" (
  clip-studio\.venv\Scripts\python.exe clip-studio\download_voices.py
)

start "Creator Forge Unified API (Clip Studio + CINEFORGE Intelligence)" /min clip-studio\.venv\Scripts\python.exe -m uvicorn app.server:app --app-dir clip-studio --host 127.0.0.1 --port 8765
npm run dev
