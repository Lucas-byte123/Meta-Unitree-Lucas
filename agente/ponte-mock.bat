@echo off
rem Ponte sem robo: so imprime o que faria. Deixe esta janela aberta.
cd /d "%~dp0"
set PYTHONUTF8=1
.venv\Scripts\python.exe ponte.py --robo mock
pause
