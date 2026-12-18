@echo off
title Windows Input Device Host
cd /d "%~dp0"

if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" main.py
    exit /b
)
if exist ".venv\Scripts\python.exe" (
    start "" ".venv\Scripts\python.exe" main.py
    exit /b
)

where pythonw >nul 2>nul
if %ERRORLEVEL% equ 0 (
    start "" pythonw main.py
    exit /b
)

where python >nul 2>nul
if %ERRORLEVEL% equ 0 (
    start "" python main.py
    exit /b
)

echo [ERROR] Python was not found in your system PATH.
pause
