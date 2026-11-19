@echo off
rem Agente com voz. Abra antes o ponte-mock.bat (ou a ponte do robo).
rem Enter vazio grava, fale, Enter de novo manda. Digitar tambem funciona.
cd /d "%~dp0"
set PYTHONUTF8=1
set HF_HUB_DISABLE_SYMLINKS_WARNING=1
.venv\Scripts\python.exe agente.py --voz
pause
