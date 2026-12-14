@echo off
chcp 65001 >NUL
cd /d "%~dp0"
set "DOTENV_PATH=%~dp0.env"
if not exist "%~dp0logs" mkdir "%~dp0logs"
python kurs_bot.py >> "%~dp0logs\kurs_bot.log" 2>&1
