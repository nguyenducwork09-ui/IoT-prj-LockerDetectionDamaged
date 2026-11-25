@echo off
cd /d "%~dp0"
echo ========================================================
echo   DANG KHOI DONG HE THONG KIOSK VA EVENT RECORDER...
echo ========================================================
python -m streamlit run gateway/app/kiosk.py
pause
