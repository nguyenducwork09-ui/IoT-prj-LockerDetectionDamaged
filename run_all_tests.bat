@echo off
cd /d "%~dp0"
echo ========================================================
echo   CHAY TOAN BO UNIT TEST TV3 (PHASE 1 VA KICH BAN 8)
echo ========================================================
python tests/test_phase1_db_otp.py
echo.
python tests/test_scenario_8.py
echo.
echo ========================================================
echo   HOAN TAT KIEM THU!
echo ========================================================
pause
