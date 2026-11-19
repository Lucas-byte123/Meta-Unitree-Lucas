@echo off
rem Agente so com texto. Abra antes o ponte-mock.bat (ou a ponte do robo).
cd /d "%~dp0"
set PYTHONUTF8=1
.venv\Scripts\python.exe agente.py
pause
