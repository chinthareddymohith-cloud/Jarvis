@echo off
cd /d "C:\Users\chint\Desktop\Jarvis"

:: Start FastAPI server minimized only if port 5000 is not already running
netstat -ano | findstr ":5000 " | findstr "LISTENING" >nul
if errorlevel 1 (
    start /min "JARVIS_SERVER" ".\venv\Scripts\python.exe" server.py
    timeout /t 2 /nobreak >nul
)

:: Open J.A.R.V.I.S. in a frameless standalone app window
start "" msedge --app=http://127.0.0.1:5000