@echo off
rem Ponte do Go2 REAL por Wi-Fi (WebRTC). So truques parados: andar e girar ficam desligados.
rem Antes: app da Unitree fechado e alguem com o controle fisico na mao.
cd /d "%~dp0"
set PYTHONUTF8=1
set IP=%1
if "%IP%"=="" set /p IP=IP do robo (ex.: 192.168.1.102): 
echo.
echo  ATENCAO: o robo vai obedecer o agente. Controle fisico na mao.
echo  Para parar: diga ou digite "para", feche esta janela, ou use o controle.
echo.
.venv\Scripts\python.exe ponte.py --robo go2-webrtc --ip %IP%
pause
