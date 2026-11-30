@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv (
    echo [1/3] Virtual muhit yaratilmoqda...
    py -3.12 -m venv .venv 2>nul || python -m venv .venv
)
call .venv\Scripts\activate.bat
echo [2/3] Kutubxonalar o'rnatilmoqda...
pip install -q -r requirements.txt
echo [3/3] Baza tayyorlanmoqda va bot ishga tushmoqda...
alembic upgrade head
python -m src.main
pause
