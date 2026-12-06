#!/bin/sh
# RocesFilm trên Mac/Linux: bấm đúp (đổi tên thành startApp.command trên Mac) hoặc chạy ./startApp.sh
cd "$(dirname "$0")"
python3 -c "import openpyxl" 2>/dev/null || python3 -m pip install --user openpyxl
python3 app.py "$@"
