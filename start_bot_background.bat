@echo off
chcp 65001 >nul

REM Переход в директорию скрипта
cd /d "%~dp0"

REM Запуск бота в фоне без окна (используя pythonw)
pythonw bot.py

REM Скрипт завершится сразу, бот будет работать в фоне
exit
