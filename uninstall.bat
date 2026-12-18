@echo off
title Windows Input Device Host - Uninstaller
cd /d "%~dp0"

if exist "%LOCALAPPDATA%\Programs\WinInputHost\WinInputHost.exe" (
    "%LOCALAPPDATA%\Programs\WinInputHost\WinInputHost.exe" --uninstall
    exit /b
)
where python >nul 2>nul
if %ERRORLEVEL% equ 0 (
    python main.py --uninstall
    exit /b
)

echo [ERROR] Could not locate WinInputHost uninstaller.
pause
