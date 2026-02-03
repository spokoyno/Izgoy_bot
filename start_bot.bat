@echo off
chcp 65001 >nul
title IzgoyBot
echo Запуск бота...

REM Проверка наличия Python
python --version >nul 2>&1
if errorlevel 1 (
    echo Ошибка: Python не найден! Установите Python и добавьте его в PATH.
    pause
    exit /b 1
)

REM Переход в директорию скрипта
cd /d "%~dp0"

REM Запуск бота в фоне
start /B python bot.py

REM Небольшая задержка для проверки запуска
timeout /t 2 /nobreak >nul

echo Бот запущен в фоновом режиме!
echo Для остановки бота используйте диспетчер задач (Ctrl+Shift+Esc)
echo или закройте это окно.
pause
