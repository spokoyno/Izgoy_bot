@echo off
chcp 65001 >nul
title Остановка IzgoyBot

echo Остановка бота...

REM Остановить все процессы Python, запущенные из этой директории
REM (Это остановит ВСЕ Python процессы, будьте осторожны!)
taskkill /F /FI "WINDOWTITLE eq IzgoyBot*" /T >nul 2>&1
taskkill /F /IM python.exe /FI "WINDOWTITLE eq *bot.py*" /T >nul 2>&1

REM Более безопасный способ - остановить только процессы bot.py
for /f "tokens=2" %%a in ('tasklist /FI "IMAGENAME eq python.exe" /FO LIST ^| findstr /I "PID"') do (
    wmic process where "ProcessId=%%a" get CommandLine 2>nul | findstr /I "bot.py" >nul
    if not errorlevel 1 (
        taskkill /F /PID %%a >nul 2>&1
        echo Остановлен процесс бота (PID: %%a)
    )
)

echo.
echo Бот остановлен!
timeout /t 2 /nobreak >nul
