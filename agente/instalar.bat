@echo off
rem Instala o agente no Windows: ambiente Python 3.11, dependencias, voz do Caramelo e .env.
cd /d "%~dp0"
py -3.11 -m venv .venv || (echo Precisa do Python 3.11: winget install Python.Python.3.11 & pause & exit /b 1)
.venv\Scripts\python -m pip install -r requirements.txt || (pause & exit /b 1)
if not exist modelos\piper mkdir modelos\piper
for %%e in (onnx onnx.json) do if not exist modelos\piper\pt_BR-faber-medium.%%e curl.exe -fL -o modelos\piper\pt_BR-faber-medium.%%e "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/faber/medium/pt_BR-faber-medium.%%e"
if not exist .env copy .env.example .env >nul
findstr /r "^ANTHROPIC_API_KEY=. ^GEMINI_API_KEY=." .env >nul || echo Falta a chave: edite agente\.env
echo Pronto. Teste: ponte-mock.bat e depois caramelo-texto.bat.
pause
