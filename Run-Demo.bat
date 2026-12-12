@echo off
cd /d "%~dp0"
python run_demo.py
echo.
python test_inventory.py
pause
