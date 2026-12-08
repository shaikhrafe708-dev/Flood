@echo off
REM Checks everything and pre-loads demo results so the first click is instant.
cd /d "%~dp0"
call venv\Scripts\activate
python scripts\06_selftest.py
pause
