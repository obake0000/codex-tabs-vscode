@echo off
cd /d "%~dp0"
python -X utf8 install.py
if errorlevel 1 (echo Failed & pause & exit /b 1)
echo Done. Open a new VS Code window.
pause
