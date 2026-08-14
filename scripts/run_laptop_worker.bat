@echo off
REM ====================================================================
REM Исполнительный командный скрипт воркера БСЧ ГЛОНАСС для Windows
REM ====================================================================

chcp 65001 > nul
cd /d "%~dp0.."

echo [%DATE% %TIME%] Запуск воркера БСЧ ГЛОНАСС...

REM Запуск через uv или venv
if exist .venv\Scripts\python.exe (
    .venv\Scripts\python.exe scripts\run_laptop_worker.py
) else (
    uv run python scripts\run_laptop_worker.py
)

echo [%DATE% %TIME%] Воркер завершил работу.
