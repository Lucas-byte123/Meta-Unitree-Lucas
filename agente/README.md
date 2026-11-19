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

Precisa de Python 3.11 e de uma chave da API do Claude ([console.anthropic.com/settings/keys](https://console.anthropic.com/settings/keys); a API é cobrada à parte da assinatura, com créditos em Billing). O Gemini é reserva opcional.

| Sistema | Passos |
|---|---|
| Windows | Dois cliques em `instalar.bat` |
| Linux | Uma vez: `sudo apt install build-essential portaudio19-dev libportaudio2 curl`. Depois: `./instalar.sh` (usa o `uv` se tiver, senão o `python3.11`) |

O instalador cria o `.venv`, instala as dependências, baixa a voz do Caramelo (Piper, 60 MB, em `modelos/`) e cria o `.env` a partir do `.env.example`. **Coloque a chave no `.env`**: ele fica fora do git e nunca deve ser commitado. Na primeira vez com voz, o Whisper baixa o modelo `small` (~480 MB).

Testado do zero no Ubuntu 22.04 em 19/11/2026 (30 s, fora o modelo do Whisper). No Linux não são instalados os pacotes CUDA do Windows.

Com `voz.dispositivo: auto` o Whisper usa a GPU se houver e a CPU se não houver.

| Windows | Linux | O que faz |
|---|---|---|
| `ponte-mock.bat` | `./ponte-mock.sh` | Ponte sem robô: só imprime o que faria |
| `ponte-go2.bat` | `./ponte-go2.sh <IP>` | Ponte no Go2 real (sem andar nem girar) |
| — | `./checar-go2.sh <IP>` | Confere a conexão com o Go2 sem mover nada |
| `caramelo-texto.bat` | `./caramelo-texto.sh` | Agente: você digita |
| `caramelo-voz.bat` | `./caramelo-voz.sh` | Agente: Enter grava, fale, Enter manda |

## Rodar sem robô

1. Terminal 1: `ponte-mock` (`.bat` ou `.sh`).
2. Terminal 2: `caramelo-texto` e digite "senta", "dá a pata e depois levanta", "para". Ou `caramelo-voz` para falar no microfone padrão do sistema.

Medido no Windows com GPU: transcrição 0,1 a 0,2 s, Claude ~1 a 2 s. "Para" falado ou digitado pula o LLM.

## Rodar no Go2 (só com alguém segurando o controle)

1. Feche o app da Unitree no celular (forçar parada): o robô aceita um cliente por vez (`RobotBusyError`).
2. PC e Go2 no mesmo Wi-Fi. `checar-go2.sh <IP>` (ou `.venv\Scripts\python checar_go2.py --ip <IP>` no Windows) confere a conexão sem mover nada.
3. Terminal 1: `ponte-go2` com o IP do robô.
4. Terminal 2: `caramelo-voz` ou `caramelo-texto`.

Para parar: diga ou digite "para", feche a janela da ponte, ou use o controle físico.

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

```
.venv/bin/python -m pytest -q tests        # Windows: .venv\Scripts\python -m pytest -q tests
```

Sem robô e sem rede: o agente roda contra a ponte de verdade (com `RoboMock`) e um LLM falso.

## Arquivos

| Arquivo | Papel |
|---|---|
| `instalar.bat`, `instalar.sh`, `.env.example` | Instalação em um passo; o `.env` com a chave fica fora do git |
| `agente.py` | Entrada de texto, palavra de parar, cliente da ponte com heartbeat, sequência com ack, log em `log/` |
| `fala.py` | Voz do Caramelo: Piper local na caixa de som; corta com "para", frase nova ou ao gravar |
| `voz.py` | Microfone (16 kHz) e faster-whisper com dica de vocabulário; silêncio e toque curto são ignorados |
| `cerebro.py` | Persona + fatos, chamada ao Claude ou ao Gemini com lista fechada, troca de modelo quando um falha |
| `config/agente.yaml` | Modelos, ações, palavras de parar, prazos |
| `config/persona.md`, `config/fatos_ceia.md` | O Caramelo e os fatos do CEIA/AKCIT (do `teleop-g1-agent`) |
| `ponte.py`, `checar_go2.py`, `teclado.py` | Do `mvp-gesto`; a ponte ganhou o bloqueio de movimento (`--com-movimento` libera) |
