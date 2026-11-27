@echo off
title Smart Assistant - Background Voice Service (Hey Jarvis)
cd /d "%~dp0"

echo ===================================================
echo     SMART ASSISTANT - BACKGROUND VOICE SERVICE
echo     Wake Word: "hey jarvis" | Sleep: "go to sleep"
echo ===================================================
echo.

python voice_service.py

pause
