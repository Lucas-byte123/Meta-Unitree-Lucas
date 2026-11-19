#!/bin/bash
# Agente com voz. Abra antes o ponte-mock.sh (ou o ponte-go2.sh).
# Enter vazio grava, fale, Enter de novo manda. Digitar tambem funciona.
cd "$(dirname "$0")"; export PYTHONUTF8=1 HF_HUB_DISABLE_SYMLINKS_WARNING=1
.venv/bin/python agente.py --voz
read -rp "Enter para fechar"
