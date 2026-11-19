#!/bin/bash
# Instala o agente no Linux: ambiente Python 3.11, dependências, voz do Caramelo e .env.
# Antes, uma vez: sudo apt install build-essential portaudio19-dev libportaudio2 curl
set -e
cd "$(dirname "$0")"
if command -v uv >/dev/null; then
    uv venv --python 3.11 .venv
    uv pip install --python .venv/bin/python -r requirements.txt
elif command -v python3.11 >/dev/null; then
    python3.11 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
else
    echo "Precisa do Python 3.11 ou do uv (https://docs.astral.sh/uv/)."; exit 1
fi
mkdir -p modelos/piper
for e in onnx onnx.json; do
    f="modelos/piper/pt_BR-faber-medium.$e"
    [ -s "$f" ] || curl -fsSL -o "$f" "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/faber/medium/pt_BR-faber-medium.$e"
done
[ -f .env ] || { cp .env.example .env; chmod 600 .env; }
grep -qE '^(ANTHROPIC|GEMINI)_API_KEY=.+' .env || echo "Falta a chave: edite agente/.env"
echo "Pronto. Teste: ./ponte-mock.sh num terminal e ./caramelo-texto.sh em outro."
