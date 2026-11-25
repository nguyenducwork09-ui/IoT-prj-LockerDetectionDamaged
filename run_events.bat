@echo off
cd /d "%~dp0"
echo ========================================================
echo   DANG KHOI DONG EVENT RECORDER DOC LAP (PORT 8502)...
echo ========================================================
python -m streamlit run gateway/app/events.py --server.port 8502
pause
