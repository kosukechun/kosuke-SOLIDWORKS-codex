@echo off
chcp 65001 >nul
cd /d "%~dp0"
swbridge.exe verify --cad
if errorlevel 1 echo Connection check failed. Review the error above.
pause
