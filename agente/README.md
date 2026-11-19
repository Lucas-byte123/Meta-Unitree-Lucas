# Agente Caramelo

O Caramelo, robô cachorro do CEIA (Unitree Go2 comum), obedecendo um agente de IA. Hoje você **digita ou fala no microfone do PC**, o agente (Claude Haiku, com Gemini de reserva) responde como o Caramelo e escolhe ações de uma lista fechada, e a `ponte.py` executa no robô por WebRTC. Próximo passo: falar e ouvir o Caramelo pelos óculos Ray-Ban Meta.

Estado, decisões e próximos passos em [docs/agente.md](../docs/agente.md); regras de segurança no [AGENTS.md](../AGENTS.md). O cérebro segue o padrão do `teleop-g1-agent` (AKCIT-RL, privado); a ponte é a do [`mvp-gesto`](../mvp-gesto/) com o movimento bloqueado por padrão.

Tudo aqui roda **de dentro de `agente/`**, com ambiente virtual próprio (separado do `mvp-gesto`).

```
você fala ou digita -> [tem "para"? -> parar direto, sem LLM]
            -> agente.py -> Claude Haiku: {"fala", "acoes": [lista fechada]} -> confere de novo
            -> ponte.py (valida, recusa movimento, heartbeat) -> WebRTC -> Go2
```

## Instalar

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
"ANTHROPIC_API_KEY=<chave do console.anthropic.com>" | Out-File -Encoding ascii .env   # fica fora do Git
"GEMINI_API_KEY=<chave do aistudio.google.com>" | Out-File -Append -Encoding ascii .env   # reserva, opcional
# voz do Caramelo (Piper, 60 MB, fora do Git)
mkdir modelos\piper
foreach ($e in "onnx", "onnx.json") { curl.exe -L -o modelos\piper\pt_BR-faber-medium.$e "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/faber/medium/pt_BR-faber-medium.$e" }
```

### No Linux (testado no Ubuntu 22.04, sem GPU, em 13/11/2026)

```bash
sudo apt install build-essential portaudio19-dev libportaudio2
uv venv --python 3.11 .venv            # ou python3.11 -m venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
echo "ANTHROPIC_API_KEY=<chave>" > .env && chmod 600 .env
mkdir -p modelos/piper && for e in onnx onnx.json; do curl -L -o modelos/piper/pt_BR-faber-medium.$e "https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/faber/medium/pt_BR-faber-medium.$e"; done
```

Os `.sh` fazem o papel dos `.bat`: `./ponte-mock.sh` ou `./ponte-go2.sh <IP>` num terminal, `./caramelo-texto.sh` ou `./caramelo-voz.sh` em outro. Com `voz.dispositivo: auto` o Whisper usa a GPU se houver e a CPU se não houver; na CPU a transcrição leva cerca de 1 a 2 s em vez de 0,1 a 0,2 s (estimativa, não medido com precisão).

## Rodar sem robô

```powershell
$env:PYTHONUTF8=1
.venv\Scripts\python ponte.py --robo mock      # terminal 1
.venv\Scripts\python agente.py                 # terminal 2: digite "senta", "dá a pata e depois senta", "para"
```

Com voz (microfone padrão do sistema; a fala vira texto no PC, com faster-whisper na GPU ou na CPU):

```powershell
.venv\Scripts\python agente.py --voz         # Enter vazio grava, fale, Enter de novo manda
```

Medido com áudio de teste: transcrição 0,1 a 0,2 s, Claude ~1 s. "Para" falado também pula o LLM.
Digitar continua valendo no modo voz (inclusive "para").

## Rodar no Go2 (só com alguém segurando o controle)

1. Feche o app da Unitree (o robô aceita um cliente por vez).
2. `.venv\Scripts\python checar_go2.py` confere a conexão sem mover nada.
3. Terminal 1: `.venv\Scripts\python ponte.py --robo go2-webrtc --ip <IP do robô>`
4. Terminal 2: `.venv\Scripts\python agente.py`

## Segurança

| Camada | O que faz |
|---|---|
| Palavra de parar | "para", "pare", "parar", "stop"... param o robô na hora, sem LLM, e cancelam o que estava pendente |
| Lista fechada no LLM | A saída estruturada só aceita `sentar`, `levantar`, `cumprimentar` e `parar`; no máximo 3 por vez |
| Conferência no agente | Ação fora da lista é descartada; JSON quebrado ou LLM fora do ar = nenhuma ação |
| Ponte | Valida de novo; **andar e girar são recusados** se não passar `--com-movimento`; cooldown entre truques |
| Heartbeat | A cada 0,1 s; se o agente cair ou travar, a ponte para o robô em 0,3 s |
| Sequência | Uma ação por vez, esperando o robô confirmar; uma falha ou frase nova cancela o resto |

## Testes

```powershell
.venv\Scripts\python -m pytest -q tests
```

Sem robô e sem rede: o agente roda contra a ponte de verdade (com `RoboMock`) e um LLM falso.

## Arquivos

| Arquivo | Papel |
|---|---|
| `agente.py` | Entrada de texto, palavra de parar, cliente da ponte com heartbeat, sequência com ack, log em `log/` |
| `fala.py` | Voz do Caramelo: Piper local na caixa de som; corta com "para", frase nova ou ao gravar |
| `voz.py` | Microfone (16 kHz) e faster-whisper com dica de vocabulário; silêncio e toque curto são ignorados |
| `cerebro.py` | Persona + fatos, chamada ao Claude ou ao Gemini com lista fechada, troca de modelo quando um falha |
| `config/agente.yaml` | Modelos, ações, palavras de parar, prazos |
| `config/persona.md`, `config/fatos_ceia.md` | O Caramelo e os fatos do CEIA/AKCIT (do `teleop-g1-agent`) |
| `ponte.py`, `checar_go2.py`, `teclado.py` | Do `mvp-gesto`; a ponte ganhou o bloqueio de movimento (`--com-movimento` libera) |
