@echo off
title Building Windows Dynamic Island .EXE
echo ========================================================
echo   Building Windows Dynamic Island Standalone Executable
echo ========================================================
echo.
cd /d "%~dp0"
call .venv\Scripts\activate.bat

echo [*] Checking PyInstaller...
pip show pyinstaller >nul 2>&1
if %errorlevel% neq 0 (
    echo [*] Installing PyInstaller into .venv...
    pip install pyinstaller
)

echo [*] Compiling standalone windowless DynamicIsland.exe...
pyinstaller --noconsole --onefile ^
    --name="DynamicIsland" ^
    --icon="assets/app_icon.ico" ^
    --collect-all winrt ^
    --clean ^
    main.py

echo.
if exist "dist\DynamicIsland.exe" (
    echo ========================================================
    echo   [SUCCESS] Standalone Executable created!
    echo   Path: %~dp0dist\DynamicIsland.exe
    echo.
    echo   1. Double click dist\DynamicIsland.exe to run.
    echo   2. Right-click Tray icon or click 'Startup' in cards
    echo      to enable automatic startup on Windows boot!
    echo ========================================================
) else (
    echo [!] Build failed. Please inspect errors above.
)
pause
