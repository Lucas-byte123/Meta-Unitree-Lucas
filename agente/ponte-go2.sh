#!/bin/bash
# Ponte do Go2 REAL por Wi-Fi (WebRTC). So truques parados: andar e girar ficam desligados.
# Antes: app da Unitree fechado e alguem com o controle fisico na mao.
cd "$(dirname "$0")"; export PYTHONUTF8=1
IP="$1"; [ -z "$IP" ] && read -rp "IP do robo (ex.: 192.168.1.102): " IP
echo; echo " ATENCAO: o robo vai obedecer o agente. Controle fisico na mao."
echo " Para parar: diga ou digite \"para\", feche esta janela, ou use o controle."; echo
.venv/bin/python ponte.py --robo go2-webrtc --ip "$IP"
read -rp "Enter para fechar"
