@echo off
title Windows Input Device Host - Installer
cd /d "%~dp0"

if exist "dist\WinInputHost.exe" (
    start "" "dist\WinInputHost.exe" --setup
    exit /b
)
if exist "WinInputHost.exe" (
    start "" "WinInputHost.exe" --setup
    exit /b
)
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" main.py --setup
    exit /b
)
where pythonw >nul 2>nul
if %ERRORLEVEL% equ 0 (
    start "" pythonw main.py --setup
    exit /b
)
where python >nul 2>nul
if %ERRORLEVEL% equ 0 (
    start "" python main.py --setup
    exit /b
)

echo [ERROR] Neither WinInputHost.exe nor Python was found.
pause
