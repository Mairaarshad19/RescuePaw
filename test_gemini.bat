@echo off
cd /d "%~dp0"
if not exist venv\Scripts\python.exe (
  echo Run run.bat first, then this file.
  pause
  exit /b 1
)
venv\Scripts\python test_gemini.py
pause
