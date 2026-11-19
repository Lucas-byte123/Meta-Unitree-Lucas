#!/bin/bash
# Confere a conexao com o Go2 sem mover nada. App da Unitree fechado.
cd "$(dirname "$0")"; export PYTHONUTF8=1
IP="$1"; [ -z "$IP" ] && read -rp "IP do robo: " IP
.venv/bin/python checar_go2.py --ip "$IP"
read -rp "Enter para fechar"
