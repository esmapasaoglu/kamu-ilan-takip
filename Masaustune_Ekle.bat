@echo off
cd /d "%~dp0"
python -m pip install -q -r requirements.txt
python -m playwright install chromium
python masaustune_ekle.py
pause
