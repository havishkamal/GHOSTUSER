@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Please run setup.bat first.
  pause
  exit /b 1
)
start "GhostUser demo shop (keep open)" .venv\Scripts\python.exe -m demo_site.server --port 8000
echo Your browser should open shortly. If it does not, go to http://localhost:8501
echo To stop: close this window and the demo shop window.
.venv\Scripts\python.exe -m streamlit run app.py --server.headless false --server.port 8501
pause
