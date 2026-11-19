#!/bin/bash
# Agente so com texto. Abra antes o ponte-mock.sh (ou o ponte-go2.sh).
cd "$(dirname "$0")"; export PYTHONUTF8=1
.venv/bin/python agente.py
read -rp "Enter para fechar"
