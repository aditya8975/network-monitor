@echo off
setlocal
cd /d "%~dp0"
title Network Monitor
where python >nul 2>nul
if errorlevel 1 (
    echo Python 3.9+ was not found. Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
    pause
    exit /b 1
)
if not exist venv (
    echo Creating virtual environment...
    python -m venv venv || (pause & exit /b 1)
)
call venv\Scripts\activate.bat
python -c "import flask, psutil" >nul 2>nul
if errorlevel 1 (
    echo Installing dependencies...
    python -m pip install -r requirements.txt || (pause & exit /b 1)
)
start "" http://127.0.0.1:5000
python app.py
pause
