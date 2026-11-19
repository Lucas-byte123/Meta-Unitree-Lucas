# AGENTS.md

Instruções para assistentes de código (Claude Code, Codex, Cursor...) neste repositório. Vale também para pessoas novas no projeto.

## O projeto

Controlar os robôs Unitree **Go2 EDU** (primeiro) e **G1 EDU** (depois) com gestos de mão vistos pela câmera dos óculos **Ray-Ban Meta Gen 2**. Meta futura: apontar para um ponto no chão e o Go2 ir até lá.

```
óculos --Bluetooth (Meta DAT SDK)--> celular Android (MediaPipe + filtro)
       --Wi-Fi, WebSocket JSON--> ponte.py (Python) --WebRTC ou DDS--> robô
```

Antes de mudar algo grande, leia: [`docs/plano.md`](docs/plano.md) (o que falta, por trilha), [`docs/arquitetura.md`](docs/arquitetura.md) (como e por quê), [`docs/operacao.md`](docs/operacao.md) (como ligar tudo e testar com o robô) e [`docs/pesquisa.md`](docs/pesquisa.md) (SDKs, fontes). O estado atual de cada parte está **só** no [README](README.md#estado).

## Mapa do repositório

| Caminho | O que é |
|---|---|
| `mvp-gesto/ponte.py` | Servidor WebSocket; valida comandos, limita velocidade, para o robô. Backends `mock`, `go2`, `g1` e `go2-webrtc` (este com `requirements-webrtc.txt`). O comentário do topo é a definição do protocolo. |
| `mvp-gesto/filtro.py` | Filtro anti-disparo: gesto de cada frame -> ação. Sem dependências. |
| `mvp-gesto/gesto_webcam.py` | MediaPipe na webcam ou em vídeo -> filtro -> ponte. Referência para o app Android. |
| `mvp-gesto/teclado.py` | Cliente de teste: manda ações digitadas, com heartbeat. `segurar` e `teste_heartbeat` servem para os testes de parada. |
| `mvp-gesto/checar_go2.py` | 1º passo da sessão com o robô: conecta por WebRTC e lê o modo, sem mover nada. |
| `mvp-gesto/tests/` | `unittest` do filtro, da ponte e do teclado, sem robô e sem câmera. |
| `app-android/` | App Android: câmera do celular ou dos óculos (SDK Meta DAT) -> MediaPipe -> filtro -> ponte. Como rodar e o que cuidar ao mexer nele: [`app-android/README.md`](app-android/README.md). |
| `dados/` | CSVs gravados pelo app (gesto e confiança de cada quadro) e o script que os resume. |
| `mvp-gesto/` (apontar) | `geometria.py`, `tags.py`, `calibrar.py`, `gerar_impressao.py`, `apontar_quadros.py`, `ler_odometria.py`: o apontar com AprilTag ([`docs/apontar.md`](docs/apontar.md)). |

## App Android (`app-android/`)

- Mesma configuração do app de exemplo do SDK dos óculos: `minSdk 31`, `compileSdk 36`, JDK 17, Kotlin 2.2, Compose.
- SDK dos óculos (Meta DAT) 1.0.1, no Maven Central, sem token. Para consultar a documentação dele, use o MCP `https://mcp.developer.meta.com/wearables` (público, sem autenticação) em vez de adivinhar a API.
- Testar com o celular no cabo: `adb reverse tcp:8765 tcp:8765` e a ponte em `ws://localhost:8765`.
- Óculos: quadros pedidos com `compressVideo = false` chegam em YUV I420 (`ConversorI420.kt`). A fonte "falsos" usa o MockDeviceKit do SDK com a câmera traseira do celular, para testar o caminho do SDK sem os óculos.

## Comandos

Tudo do Python roda **de dentro de `mvp-gesto/`** e com o ambiente virtual ativo. Use **Python 3.11**: o MediaPipe não tem versão para o 3.14, e o `python3` do sistema pode ser o 3.14.

```
cd mvp-gesto
python3.11 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
python -m unittest                  # 109 testes, ~15 s; rodar antes de todo commit que mexe em Python
python ponte.py --robo mock         # terminal 1
python gesto_webcam.py              # terminal 2 (webcam)
python gesto_webcam.py --video x.mp4 --ponte nenhuma --log x.csv   # medir em vídeo gravado
python teclado.py                   # no lugar da webcam: frente, parar, mover 0.2 0 0, segurar frente 3, teste_heartbeat
```

No Windows: `.venv\Scripts\activate` no lugar do `source`, e `$env:PYTHONUTF8 = "1"` antes da ponte (sem isso a biblioteca WebRTC quebra ao imprimir emoji). Mais em [`docs/operacao.md`](docs/operacao.md).

O modelo `gesture_recognizer.task` é baixado sozinho na primeira execução (fica fora do git). Se o `pip` falhar com `SSLEOFError` no `files.pythonhosted.org`, é a rede ou o sandbox, não o `requirements.txt`: tente de novo fora do sandbox.

## Regras de segurança (não negociáveis)

O código comanda robôs de verdade, de 15 kg (Go2) e 35 kg (G1).

- **Nunca rode a ponte com `--robo go2`, `--robo g1` ou `go2-webrtc`.** Só `--robo mock`. Testes com robô são feitos por pessoas, com uma segunda pessoa no controle físico.
- **Não afrouxe os limites da ponte** sem pedido explícito: `VEL_MAX_LINEAR` 0,3 m/s, `VEL_MAX_GIRO` 0,6 rad/s, `DURACAO_MOVIMENTO_S` 1 s, `HEARTBEAT_TIMEOUT_S` 0,3 s.
- **`parar` nunca espera:** sem cooldown, sem fila na frente, sempre o último comando a chegar no robô.
- **Desconexão ou heartbeat perdido = parar.** Qualquer cliente novo (o app, por exemplo) manda heartbeat a cada 100 ms a partir do processamento de frames, e fecha a conexão quando sai de cena.
- **Lista fechada de ações.** Nada de comando livre vindo do celular, de LLM ou de voz sem passar pela validação da ponte.
- **A chave AES do Go2 (`UNITREE_AES_128_KEY`) é segredo:** só em variável de ambiente, nunca em arquivo do repositório nem na linha de comando.
- **G1: nunca `Damp`** (tira o torque e o humanoide cai). Primeiros testes sempre no pórtico.
- A ponte **não roda no celular**: o vigia de segurança precisa sobreviver se o celular cair.

## Decisões já tomadas (não reabrir sem motivo novo)

- **Sem simulação.** O `unitree_mujoco` não tem os comandos de alto nível (`Move`, `Hello`...) e não há política de locomoção pronta para o Go2. Desenvolve-se em `mock` e testa-se no robô real.
- **Dois caminhos até o robô:** A = ponte no PC + WebRTC; B = ponte no Jetson do robô + SDK oficial. O Jetson do Go2 EDU não tem Wi-Fi: precisa de adaptador USB.
- **Uma base e duas trilhas** ([plano](docs/plano.md#uma-base-e-duas-trilhas)): o Go2 comum, que é o robô testado, só tem o caminho A, porque não tem Jetson; o Go2 EDU tem os dois, e o B é o destino dele. App, gestos, filtro, protocolo e ponte são os mesmos nas duas.
- **Não atualizar o firmware do Go2 comum** (1.1.7): a partir do 1.1.15 ele exige a chave AES, e há relato de Go2 comum que não conecta no 1.1.15.
- **A ponte fica em Python**; o celular só reconhece e manda comandos.
- **MediaPipe fixado em 0.10.35** (a 1.x não foi testada).

## O que precisa ficar igual em vários lugares

Ao mudar um destes, atualize os outros no mesmo commit:

| O quê | Onde |
|---|---|
| Protocolo JSON | comentário do topo de `ponte.py`, `docs/arquitetura.md`, `ClientePonte.kt` |
| Mapa gesto -> ação | `MAPA` em `gesto_webcam.py`, `MAPAS` em `FiltroGesto.kt`, `mvp-gesto/README.md` |
| Regras do filtro (confiança 0,65 / 0,55 no parar; 500 ms / 200 ms no parar) | `filtro.py` e `FiltroGesto.kt`, com os mesmos casos de teste |
| Estado do projeto | **só** a tabela "Estado" do `README.md`; os outros documentos apontam para ela |
| Número de testes | `AGENTS.md`, `mvp-gesto/README.md`, `app-android/README.md`, tabela "Estado" do `README.md` |

## Convenções

- **Tudo em português:** nomes no código, comentários, docs, mensagens de commit. Os nomes das categorias do MediaPipe (`Thumb_Up`...) e das APIs da Unitree (`StopMove`...) ficam como são.
- Texto do `cv2.putText` **sem acentos** (o OpenCV não desenha fora do ASCII).
- Docs: frases curtas, tabelas, datas absolutas (dd/mm/aaaa), fonte com link para cada afirmação sobre hardware ou SDK. O que é dedução ou não foi testado aparece marcado como tal.
- Testes com `unittest` da biblioteca padrão; o `RoboMock` guarda as chamadas em `chamadas` para os testes conferirem.
- Git: trabalhar em branch, nunca commitar direto no `main`; PR para o `main`.
- Mudança em `ponte.py` (protocolo, paradas, limites) passa por quem cuida do robô antes de entrar.
- Afirmar só o que foi verificado: "testado em mock" e "testado no robô" são coisas diferentes, e a doc deixa claro qual é qual.
