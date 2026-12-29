@echo off
chcp 65001 >nul
cd /d "%~dp0"
swbridge.exe setup
if errorlevel 1 echo Setup did not complete. Review the error above.
pause
