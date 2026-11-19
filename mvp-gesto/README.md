# mvp-gesto: o que roda no PC

A ponte, que fala com o robô, e as ferramentas para testar sem o app. O nome da pasta vem do primeiro objetivo do projeto, "um gesto, uma ação". A situação de cada parte está no [README](../README.md#estado).

## Fluxo

```
Óculos Ray-Ban Meta  --Bluetooth-->  Celular Android (app): MediaPipe -> filtro -> ação
        --WebSocket (Wi-Fi ou cabo)-->  ponte.py: lista fechada, limites, vigia
        --A: WebRTC pelo Wi-Fi, ponte no PC (Go2 comum e EDU)-->  Go2
        --B: DDS pelo cabo interno, ponte no Jetson (só EDU e G1)-->  Go2 ou G1
```

A ponte responde cada ação com um `ack`. O protocolo está no comentário do topo de [`ponte.py`](ponte.py).

## Gesto -> ação

Hoje, os gestos são os 7 que o MediaPipe reconhece sem treino, com mapas fixos. Gestos configuráveis estão no [plano](../docs/plano.md#próximas-funções).

| Gesto | Go2 | G1 |
|---|---|---|
| Thumb_Up | `cumprimentar` -> `Hello()` (dá a pata) | `cumprimentar` -> `WaveHand()` (acena) |
| Victory | `sentar` -> `Sit()` | `high_five` -> braço "high five" |
| Pointing_Up | `levantar` -> `RiseSit()` | |
| ILoveYou | | `palmas` -> braço "clap" |
| Open_Palm | `parar` -> `StopMove()` | `parar` -> `StopMove()` |

Contra disparo acidental ([`filtro.py`](filtro.py)):
- confiança mínima de 0,65, e 0,55 para o `parar`, porque um parar à toa só para o robô. O valor foi medido no celular em 28/10/2026: com 0,7, o 👍 e o ✋ quase nunca disparavam;
- gesto estável por 0,5 s, e 0,2 s para o `parar`;
- só dispara de novo depois de baixar a mão ou trocar de gesto.

A ponte ainda ignora truques por 3 s depois de cada um; o `parar` nunca espera.

Além dos truques, a ponte aceita movimento: `frente`, `tras`, `girar_esq`, `girar_dir` e `{"tipo":"mover","vx":..,"vy":..,"giro":..}`. Todo movimento para sozinho depois de 1 s se não for renovado, e a velocidade é cortada em 0,3 m/s e 0,6 rad/s. Ainda não há gesto para andar; dá para testar pelo `teclado.py`.

## Arquivos

| Arquivo | Onde roda | O que faz |
|---|---|---|
| `ponte.py` | PC (caminho A) ou Jetson (caminho B) | Servidor WebSocket. Valida as ações e chama o robô: `mock` (só imprime), `go2-webrtc` (caminho A), `go2` ou `g1` (SDK oficial, caminho B). Limita a velocidade, faz o movimento expirar e para o robô se o cliente cair ou o heartbeat sumir |
| `filtro.py` | PC (e, em Kotlin, o app) | Filtro anti-disparo: gesto de cada quadro -> ação. Sem dependências |
| `gesto_webcam.py` | PC | MediaPipe na webcam ou num vídeo -> filtro -> ponte. Faz o papel do app, sem celular |
| `teclado.py` | PC | Manda ações e velocidades digitadas, com heartbeat. `segurar` e `teste_heartbeat` servem para os testes de parada |
| `checar_go2.py` | PC | Conecta ao Go2 por WebRTC e lê o modo de movimento, sem mover nada. Primeiro passo de uma sessão |
| `tests/` | PC | Testes do filtro, da ponte e do teclado, sem robô e sem câmera |
| `requirements.txt` | | MediaPipe, OpenCV e websockets |
| `requirements-webrtc.txt` | | A biblioteca WebRTC, só para o caminho A |

## Instalação

Python 3.11 (o MediaPipe ainda não tem versão para o 3.14):

```
cd mvp-gesto
python3.11 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m unittest                 # 49 testes, ~13 s
```

O modelo de gestos (`gesture_recognizer.task`) é baixado sozinho na primeira execução do `gesto_webcam.py`.

## Sem robô

`--robo mock` cobre o protocolo e as regras de parada sem mover nada. Dois terminais, os dois em `mvp-gesto/` com o ambiente ativo:

```
python ponte.py --robo mock        # terminal 1
python gesto_webcam.py             # terminal 2: abre a webcam
python teclado.py                  # ou, no lugar da webcam: frente, parar, segurar frente 3...
```

Na primeira vez, o macOS pede acesso à câmera para o Terminal (ou libere em Ajustes do Sistema > Privacidade e Segurança > Câmera). Na janela aparecem o gesto, a confiança, a barra enchendo até disparar e a resposta da ponte. `q` ou `Esc` sai e mostra um resumo.

O que se vê no terminal 1:

| Ação | Esperado na ponte |
|---|---|
| Gesto do mapa por ~0,5 s | `[mock] executaria: ...` |
| Fechar o `gesto_webcam.py` ou o teclado | `cliente desconectado -> parar` |
| `frente` no teclado | `Move(...)` e, 1 s depois, `movimento expirou -> parar` |
| `mover 2 0 0` no teclado | Velocidade cortada para 0,3 |
| `teste_heartbeat` no teclado | `heartbeat perdido -> parar` |

Outros modos:

```
python gesto_webcam.py --ponte nenhuma                                         # só reconhecimento
python gesto_webcam.py --video gravado.mp4 --ponte nenhuma --log gravado.csv   # medir num vídeo gravado
```

## Com o robô

Sempre com uma segunda pessoa no controle físico. O roteiro completo de uma sessão, os comandos para Windows e os problemas conhecidos estão na [operação](../docs/operacao.md).

### Caminho A: ponte no PC, WebRTC

Serve ao Go2 comum e ao EDU, sem SSH nem Jetson. A ponte fala com o Go2 pela [unitree_webrtc_connect](https://github.com/legion1581/unitree_webrtc_connect).

```
brew install portaudio                       # no Mac; no Linux: sudo apt install portaudio19-dev
pip install -r requirements-webrtc.txt
python checar_go2.py --ip <ip-do-go2>                       # conecta e lê o modo, sem mover nada
python ponte.py --robo go2-webrtc --ip <ip-do-go2>          # robô e PC no mesmo roteador
python ponte.py --robo go2-webrtc --modo ap                  # ou: PC no Wi-Fi do próprio robô
```

Firmware 1.1.15 ou mais novo exige a chave AES em `UNITREE_AES_128_KEY` ([como buscar](../docs/operacao.md#antes-da-sessão)). O Go2 comum testado está no 1.1.7 e não precisa.

O robô precisa estar de pé e no modo `mcf` ou `normal` (o `checar_go2.py` mostra qual): a ponte não troca o modo. O app da Unitree precisa estar fechado, porque o robô aceita um cliente WebRTC por vez. **Não rode os exemplos da biblioteca como vêm:** o `sportmode.py` anda a 0,5 m/s e manda o robô plantar bananeira.

### Caminho B: ponte no Jetson, SDK oficial

Só no Go2 EDU e no G1, que têm o Jetson. **Ainda não rodou num robô**; as classes `go2` e `g1` da ponte seguem os exemplos oficiais.

1. **O robô obedece a um script.** SSH no Jetson pelo cabo (`ssh unitree@192.168.123.18`), instalar o [`unitree_sdk2_python`](https://github.com/unitreerobotics/unitree_sdk2_python) e rodar `example/go2/high_level/go2_sport_client.py <iface>`. Pronto quando o Go2 der a pata a partir do terminal.
2. **Ponte + teclado.** No Jetson: `python3 ponte.py --robo go2 --iface <iface>`. No PC, no mesmo Wi-Fi: `python3 teclado.py ws://<ip-do-jetson>:8765`. O Jetson do EDU não tem Wi-Fi: precisa de um adaptador USB ([arquitetura](../docs/arquitetura.md#rede-wi-fi-do-caminho-b)).

No G1, a ponte é `--robo g1`, no pórtico nos primeiros testes.

## Segurança

- Controle físico na mão de outra pessoa durante os testes.
- Só a lista fechada de ações é aceita.
- Desconexão do celular ou heartbeat perdido -> `StopMove`.
- Todo movimento expira em 1 s, e a velocidade é limitada na ponte.
- No G1, a ponte nunca chama `Damp` (ele cai).
