@echo off
cd /d "%~dp0"
set PY=
for %%v in (3.12 3.11 3.13) do (
  if not defined PY py -%%v -c "exit()" >nul 2>&1 && set PY=py -%%v
)
if not defined PY (
  echo Python 3.12 was not found. Install it from python.org, then run this file again.
  pause
  exit /b 1
)
if not exist venv\Scripts\python.exe %PY% -m venv venv
if not exist venv\installed.txt (
  echo Installing packages. The first run takes a few minutes.
  venv\Scripts\python -m pip install -r requirements.txt || goto failed
  venv\Scripts\python -m pip install -r requirements-ai.txt || echo Gemini packages failed to install. The offline chatbot will still work.
  echo done> venv\installed.txt
)
venv\Scripts\python -m streamlit run app.py
pause
exit /b
:failed
echo Installation failed. Check the internet connection and run this file again.
pause
