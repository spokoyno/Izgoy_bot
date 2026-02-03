@echo off
chcp 65001 >nul
title IzgoyBot - С логами

REM Переход в директорию скрипта
cd /d "%~dp0"

REM Создать папку для логов если её нет
if not exist "logs" mkdir logs

REM Получить текущую дату и время для имени файла лога
for /f "tokens=2 delims==" %%I in ('wmic os get localdatetime /value') do set datetime=%%I
set logfile=logs\bot_%datetime:~0,8%_%datetime:~8,6%.log

echo Запуск бота с логированием...
echo Логи сохраняются в: %logfile%
echo.

REM Запуск бота с перенаправлением вывода в файл
python bot.py >> "%logfile%" 2>&1

REM Если бот упал, показать сообщение
if errorlevel 1 (
    echo.
    echo Ошибка при запуске бота! Проверьте логи: %logfile%
    pause
)
