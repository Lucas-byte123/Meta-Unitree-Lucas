#!/bin/bash
# Ponte sem robo: so imprime o que faria. Deixe esta janela aberta.
cd "$(dirname "$0")"; export PYTHONUTF8=1
.venv/bin/python ponte.py --robo mock
read -rp "Enter para fechar"
