@echo off
chcp 65001 >NUL
cd /d "%~dp0"
set "TASK_NAME=KURS AI Bot"
set "LAUNCHER_PATH=%~dp0run_kurs.bat"
set "RUN_KEY=HKCU\Software\Microsoft\Windows\CurrentVersion\Run"

echo ============================================
echo   Автозапуск бота курса «Нейросети с нуля»
echo ============================================
echo.
echo Бот будет запускаться при каждом входе в систему
echo и работать в фоновом режиме (пост 1 раз в день).
echo.
echo Лаунчер: %LAUNCHER_PATH%
echo Лог:     %~dp0logs\kurs_bot.log
echo.
echo ВАЖНО: в файле .env должны быть заполнены
echo        KURS_BOT_TOKEN и KURS_CHANNEL_ID.
echo.

rem Автозапуск текущего пользователя через реестр — не требует прав администратора
reg add "%RUN_KEY%" /v "%TASK_NAME%" /t REG_SZ /d "cmd.exe /c %LAUNCHER_PATH%" /f

if %errorlevel% equ 0 (
    echo.
    echo [OK] Автозапуск зарегистрирован!
    echo.
    echo Удаление автозапуска:
    echo   reg delete "%RUN_KEY%" /v "%TASK_NAME%" /f
    echo.
    echo Альтернатива (задача планировщика, нужен администратор):
    echo   schtasks /create /tn "%TASK_NAME%" /tr "cmd.exe /c \"%LAUNCHER_PATH%\"" /sc onlogon /delay 0001:00 /f
) else (
    echo.
    echo [ERR] Ошибка при регистрации автозапуска
)

pause
