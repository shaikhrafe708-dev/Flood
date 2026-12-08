@echo off
REM Run this in Command Prompt (cmd), from the floodwatch folder
py -3.11 -m venv venv
call venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo Setup done. Activate later with: venv\Scripts\activate
