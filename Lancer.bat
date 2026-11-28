@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if not errorlevel 1 (set "PY=py -3") else (set "PY=python")
%PY% -c "import sys; assert sys.version_info >= (3,10)"
if errorlevel 1 goto fail
if not exist ".venv\Scripts\python.exe" (
  %PY% -m venv .venv
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -c "import telethon,qrcode,PySide6,keyring; assert telethon.__version__.startswith('1.')" >nul 2>&1
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" desktop.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo telegramClean failed. Check Python 3.10+ and the log above.
pause
exit /b 1
