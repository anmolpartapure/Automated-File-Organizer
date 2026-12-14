@echo off
setlocal
cd /d "%~dp0"
python -B -c "import tkinter, sys; assert sys.version_info >= (3, 10)" >nul 2>&1
if errorlevel 1 (
    echo This app needs Python 3.10 or newer with Tkinter.
    echo Check the Python installation and PATH, then try again.
    pause
    exit /b 1
)
where pythonw.exe >nul 2>&1
if not errorlevel 1 (
    start "" pythonw.exe -B "%~dp0app.py"
    exit /b
)
python -B app.py
if errorlevel 1 pause
