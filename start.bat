@echo off
title Smart Assistant - Version 0001 (Jarvis)
cd /d "%~dp0"

echo ===================================================
echo       SMART ASSISTANT - VERSION 0001 (JARVIS)
echo    100%% Private & On-Device AI Assistant
echo ===================================================
echo.

echo Checking Python environment...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not in PATH!
    echo Please install Python 3.10+ and try again.
    pause
    exit /b 1
)

echo Checking Ollama local AI engine...
tasklist /fi "imagename eq ollama.exe" 2>NUL | find /i /n "ollama.exe" >NUL
if "%ERRORLEVEL%"=="0" (
    echo [OK] Ollama background service is running.
) else (
    if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" (
        echo [INFO] Starting Ollama local engine (serve)...
        start "" /b "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" serve
        timeout /t 2 >nul
    ) else (
        where ollama >nul 2>&1
        if %errorlevel% equ 0 (
            echo [INFO] Starting Ollama local engine (serve)...
            start "" /b ollama serve
            timeout /t 2 >nul
        )
    )
)

echo Starting Local Assistant Server on http://localhost:8000...
start "" http://localhost:8000
python app.py

pause
