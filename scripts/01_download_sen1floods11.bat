@echo off
cd /d "%~dp0\.."
call venv\Scripts\activate
python scripts\01_download_sen1floods11.py
pause
