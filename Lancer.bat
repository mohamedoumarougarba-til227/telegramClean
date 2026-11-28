@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if not errorlevel 1 (
  set "PY=py -3"
) else (
  set "PY=python"
)
%PY% --version
if errorlevel 1 goto fail
if not exist ".venv\Scripts\python.exe" (
  %PY% -m venv .venv
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -c "import telethon; import tkinter; import qrcode; assert telethon.__version__.startswith('1.')" >nul 2>&1
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" cleaner.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Erreur. Verifiez Python 3.10 ou plus recent et la connexion Internet.
pause
exit /b 1
