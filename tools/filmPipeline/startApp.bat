@echo off
title RocesFilm
cd /d "%~dp0"
python -c "import openpyxl" 2>nul || python -m pip install openpyxl
python app.py %*
pause
