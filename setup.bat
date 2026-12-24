@echo off
setlocal
cd /d "%~dp0"
echo === GhostUser setup. This takes a few minutes. ===

set "PY=py -3"
%PY% --version >nul 2>&1 || set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if errorlevel 1 (
  echo Python 3.10 or newer was not found.
  echo Install Python 3.13 from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" in the installer. Then run setup.bat again.
  goto :fail
)

if not exist .venv %PY% -m venv .venv || goto :fail
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto :fail
.venv\Scripts\python.exe -m playwright install chromium || goto :fail
if not exist .env copy .env.example .env >nul

echo.
echo === Setup finished ===
if defined CI exit /b 0
echo Notepad will open. Paste your Gemini key right after GEMINI_API_KEY= then save and close.
echo Get a key at https://aistudio.google.com/apikey
notepad .env
echo Next: double-click check_key.bat
pause
exit /b 0

:fail
echo.
echo SETUP FAILED. The message above says why.
if not defined CI pause
exit /b 1
