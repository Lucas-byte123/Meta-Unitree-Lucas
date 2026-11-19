# Operação: ligar tudo e testar com o robô

> Atualizado em 19/11/2026. O passo a passo de uma sessão: preparar, ligar, testar e o que fazer quando algo falha. O que falta testar está no [plano](plano.md); a situação de cada parte, no [README](../README.md#estado).

## Segurança, sempre

- **Segunda pessoa com o controle físico do robô**, com prioridade sobre tudo. Sem ela, não liga a ponte com robô.
- Área demarcada e vazia.
- Até os testes de queda passarem, só movimentos curtos e lentos (a ponte já corta em 0,3 m/s e 0,6 rad/s).
- No G1: sempre no pórtico nos primeiros testes, e nunca `Damp`.

## Antes da sessão

| O quê | Como |
|---|---|
| Ambiente Python no PC | `pip install -r requirements.txt -r requirements-webrtc.txt` dentro de `mvp-gesto/`, com o `portaudio` instalado antes (`brew install portaudio` no Mac, `sudo apt install portaudio19-dev` no Linux). Depois, `python -m unittest` |
| Instalação conferida | `python checar_go2.py --modo ap` longe do robô deve falhar em uns 4 s com `LocalSignalingPortError` |
| IP fixo do robô | Reserva de DHCP no roteador. Sem isso o IP muda (já mudou de `.105` para `.106`) e a ponte não acha o robô |
| Firmware do robô | **Go2 comum: não atualizar** (fica no 1.1.7). A partir do 1.1.15 o robô exige a chave AES, e há relato de Go2 comum que não conecta no 1.1.15 ([issue #59](https://github.com/legion1581/unitree_webrtc_connect/issues/59)) |
| Chave AES (só firmware ≥ 1.1.15) | `export UNITREE_AES_128_KEY=$(unitree-fetch-aes-key --email <conta> --device-type Go2 --sn <número de série> -q)`, na conta Unitree em que o robô foi vinculado. A senha é pedida no terminal; a chave não aparece na tela nem vai para arquivo. O padrão da ferramenta é `G1`: não esqueça o `--device-type Go2` |
| App da Unitree | **Fechado.** O robô aceita um cliente WebRTC por vez (`RobotBusyError`) |
| Filmagem | Um segundo celular para filmar em câmera lenta os testes de parada e a latência |

## Ligar tudo

### Mac ou Linux

```
cd mvp-gesto && source .venv/bin/activate
python checar_go2.py --ip <ip-do-robô>                  # conecta e lê o modo, sem mover nada
python ponte.py --robo go2-webrtc --ip <ip-do-robô>     # terminal 1; sem robô: --robo mock
python teclado.py                                       # terminal 2, ou o app no celular
```

### Windows (PowerShell)

```powershell
cd <repositório>\mvp-gesto
$env:PYTHONUTF8 = "1"     # obrigatório: sem isso a biblioteca WebRTC quebra ao imprimir emoji
.venv\Scripts\python.exe ponte.py --robo go2-webrtc --ip <ip-do-robô> 2>&1 | Tee-Object -FilePath ponte.log
```

O `adb` fica em `$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe`.

### Celular

```
adb reverse tcp:8765 tcp:8765      # pelo cabo: o ws://localhost:8765 do celular chega na ponte
```

No app: fonte `óculos` → **Conectar** → gestos. Sem cabo, no campo "ponte": `ws://<ip-do-PC>:8765`. Para isso, o firewall do PC precisa liberar o Python (no Windows, o `python.exe` do `.venv`; no Mac, o sistema pergunta na primeira vez).

### Desligar

Ctrl+C na ponte: ela manda `StopMove` antes de sair (conferido em `mock` em 02/11/2026). Por isso o Ctrl+C **não** serve para simular uma queda; para isso é o `kill -9` do roteiro abaixo.

## Roteiro de uma sessão

Primeiro comandos digitados, sem gesto: assim um problema aponta para a conexão com o robô, e não para o reconhecimento. Robô de pé e no modo `mcf` ou `normal` (o `checar_go2.py` mostra qual).

| # | Teste | Como | Esperado | 05/11/2026 |
|---|---|---|---|---|
| 1 | Conexão | `checar_go2.py` | Conecta e mostra o modo | ✔ |
| 2 | Parar parado | `parar` no teclado | Resposta `ok` | ✔ |
| 3 | Truques | `cumprimentar`, `sentar`, `levantar` | O robô executa; o log mostra `robô respondeu X em Y s` | ✔ |
| 4 | Andar | `frente`, depois `girar_esq` | Anda 1 s a 0,2 m/s e para sozinho | Falta |
| 5 | Parar andando | `segurar frente 3` e `parar` no meio | Para na hora | Falta |
| 6 | Heartbeat | `teste_heartbeat` | Log `heartbeat perdido -> parar` antes de o movimento expirar | Falta |
| 7 | Cliente sai | `segurar frente 3` e Ctrl+C no teclado | Log `cliente desconectado -> parar` | Falta |
| 8 | **Queda da ponte** | `segurar frente 3` e, no meio, matar a ponte à força (comandos abaixo) | Anotar **se** o robô para sozinho e **em quanto tempo** | Falta |
| 9 | **Queda do Wi-Fi** | Ponte de novo, `segurar frente 3` e desligar o Wi-Fi do PC no meio | Anotar o mesmo. Depois, reiniciar a ponte | Falta |
| 10 | Gestos | App com a fonte `óculos` | Os gestos do mapa chegam ao robô | ✔ (4 de 4) |

Matar a ponte à força, sem deixar ela mandar `StopMove` (só a ponte, não o teclado):

```
pkill -9 -f ponte.py                                                    # Mac/Linux
Get-CimInstance Win32_Process -Filter "name='python.exe'" | ? CommandLine -like '*ponte.py*' | % { Stop-Process -Id $_.ProcessId -Force }   # Windows
```

Os testes 8 e 9 são os mais importantes: dizem o que o robô faz quando o PC some, e decidem se dá para tirar o PC do caminho ([plano](plano.md#trilha-1-go2-comum)). Se o robô não parar sozinho, a segunda pessoa para pelo controle. Os testes 8 e 9 dependem do `teclado.py` porque o mapa de gestos do Go2 ainda não tem gesto de andar.

Anote também: firmware, modo, IP, latência percebida e qualquer recusa do robô.

## Montagem testada (05/11/2026)

| Peça | Detalhe |
|---|---|
| Robô | Go2 comum (não EDU), firmware 1.1.7, modo `mcf`, sem chave AES |
| Rede | Go2 no Wi-Fi 2,4 GHz de casa (modo STA). PC no cabo, no mesmo roteador |
| PC | Windows 11, Python 3.11 em `mvp-gesto/.venv`, `PYTHONUTF8=1` |
| Celular | Galaxy S20 FE (Android 13), driver USB da Samsung, cabo com `adb reverse` |
| Óculos | Ray-Ban Meta, Developer Mode ligado; vídeo a 360x640 e 15 fps |

## Problemas conhecidos

| Sintoma | Causa | O que fazer |
|---|---|---|
| `LocalSignalingPortError` | O PC não alcança o robô: IP errado ou mudou, robô desligado, redes diferentes | Conferir o IP no roteador; reservar o IP (DHCP) |
| `RobotBusyError` | Outro cliente WebRTC conectado, em geral o app da Unitree | Fechar o app e tentar de novo |
| `AesKeyRequiredError` / `AesKeyRejectedError` | Firmware ≥ 1.1.15 sem a chave, ou chave de outro robô | Ver "Chave AES" acima |
| Ponte quebra ao imprimir no Windows | Terminal sem UTF-8 e a biblioteca imprime emoji | `$env:PYTHONUTF8 = "1"` |
| `START_ERROR_DAT_APP_ON_THE_GLASSES_UPDATE_REQUIRED` ("Your glasses need an update"), com os óculos atualizados | O componente do SDK que roda nos óculos precisa ser reinstalado | No Meta AI, **desligar o Developer Mode, esperar e ligar de novo**. Não resolveram: reiniciar os óculos, registrar de novo, o botão "Atualizar óculos". Referência: [issue #192](https://github.com/facebook/meta-wearables-dat-android/issues/192) |
| "óculos: app não registrado" | O app não está registrado no Meta AI | Fonte `óculos` → **Registrar**. Só um app de terceiros fica registrado por vez no Developer Mode |
| `Failed to read metadata... APPLICATION_ID` no log | Developer Mode sem IDs do Wearables Developer Center | Nada: é só um aviso |
| Go2 senta e levanta em seguida | Ponte antiga: parava de ler o heartbeat durante o truque | Corrigido em 12/11/2026; atualizar o repositório |
| Truque responde `TimeoutError` | O robô só responde quando o truque termina (`Hello` ~4,7 s) | O prazo dos truques é 8 s (`PRAZO_TRUQUE_S`); se passar disso, anotar qual truque e quanto tempo |
| `heartbeat perdido` sem motivo aparente | Ainda não se sabe (7 vezes num teste com a câmera do celular, 05/11/2026) | Anotar quando acontece; está no plano |
| Build do app falha no Windows | Java 25 do Android Studio não funciona com o Gradle 8.14.1 | Usar o JDK 17; no `local.properties`, caminho com barras normais (`C:/Users/...`) |
| Celular não aparece no `adb devices` (Windows) | Falta o driver USB do fabricante | Instalar o driver USB da Samsung |
