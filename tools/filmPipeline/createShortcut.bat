@echo off
cd /d "%~dp0"
python -c "import openpyxl" 2>nul || python -m pip install openpyxl
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0createShortcut.ps1"
pause
