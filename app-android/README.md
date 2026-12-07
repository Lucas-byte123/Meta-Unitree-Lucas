# App Android: gesto -> ponte

Câmera do celular ou dos óculos -> MediaPipe -> filtro anti-disparo -> WebSocket para a [ponte](../mvp-gesto/ponte.py). É o `gesto_webcam.py` em Kotlin, com os óculos no lugar da webcam. A situação está no [README](../README.md#estado); o que falta conferir, no [plano](../docs/plano.md#reconhecimento-critério-de-pronto).

## Rodar

Precisa de Android Studio (ou só do Android SDK), **JDK 17** e um celular com Android 12 ou mais novo, com Depuração USB ligada.

```
# terminal 1: a ponte, sem robô
cd mvp-gesto && source .venv/bin/activate
python ponte.py --robo mock

# terminal 2: o app no celular pelo cabo
cd app-android
adb reverse tcp:8765 tcp:8765        # o ws://localhost:8765 do celular chega na ponte do PC
./gradlew installDebug
adb shell am start -n com.metaunitree.gestos/.MainActivity
```

Ou abra a pasta `app-android/` no Android Studio e aperte Run. O modelo `gesture_recognizer.task` é baixado sozinho no primeiro build, para `app/src/main/assets/` (fora do git).

Pelo Wi-Fi, sem cabo: no menu **(+)** > **Configurar ponte** do app, `ws://<ip-do-PC>:8765` (no Mac: `ipconfig getifaddr en0`) e **Conectar**. No emulador, `ws://10.0.2.2:8765`.

Testes (os mesmos casos de `mvp-gesto/tests/test_filtro.py`, mais o conversor de imagem dos óculos):

```
./gradlew testDebugUnitTest          # 20 testes
```

No Windows: o Java 25 que vem com o Android Studio não funciona com o Gradle 8.14.1, então use o JDK 17; no `local.properties`, caminhos com barras normais (`C:/Users/...`); o celular Samsung precisa do driver USB da Samsung ([operação](../docs/operacao.md#problemas-conhecidos)).

## Fontes de imagem

No menu **(+)** > **Configurar câmera**, escolha a fonte:

| Fonte | O que usa | Para quê |
|---|---|---|
| `celular` | Câmera do celular (CameraX) | Desenvolver sem os óculos. A câmera traseira apontada para a frente, com a mão na frente dela, simula a visão dos óculos |
| `falsos` | MockDeviceKit do SDK: óculos de mentira, já registrados e com permissão, transmitindo a câmera traseira do celular | Testar o caminho do SDK sem os óculos |
| `óculos` | Ray-Ban Meta pelo SDK, a 360x640 e 15 fps | O uso de verdade |

Para os óculos de verdade, uma vez só:
1. No app Meta AI: **Configurações > Informações do app**, tocar 5 vezes no **número da versão** e ligar o **Developer Mode** ([Meta](https://wearables.developer.meta.com/docs/develop/dat/getting-started-toolkit/)). Com ele, o app roda sem os IDs do Wearables Developer Center (valores vazios em `app/build.gradle.kts`, como no app de exemplo da Meta).
2. Óculos pareados e conectados no Meta AI.
3. No nosso app, no menu **(+)** > **Configurar óculos**, toque em **Registrar no Meta AI**: abre o Meta AI para aprovar. Depois, em **Configurar câmera**, escolha `óculos` (o Meta AI pede a permissão de câmera na primeira vez).

Só um app de terceiros fica registrado por vez no Developer Mode: registrar o nosso desregistra o app de exemplo da Meta, e vice-versa. No mesmo modal, **Atualizar óculos** abre no Meta AI a atualização do componente do SDK que roda nos óculos. Se a câmera dos óculos parar com `..._UPDATE_REQUIRED`, veja os [problemas conhecidos](../docs/operacao.md#problemas-conhecidos).

O app anota no log (tag `gestos`) o que o SDK sabe dos óculos: registro, Developer Mode, firmware, compatibilidade, conexão e bateria:

```
adb logcat -s gestos
```

## Medir: o que o MediaPipe viu

Cada vez que o app abre, ele grava um CSV com uma linha por quadro (`t_ms,gesto,confianca,tem_mao,acao`, as mesmas colunas do `--log` do `gesto_webcam.py`). O arquivo é fechado quando o app sai da tela. Para puxar:

```
adb shell input keyevent KEYCODE_HOME     # fecha o arquivo
adb pull /sdcard/Android/data/com.metaunitree.gestos/files/ csv/
```

Os CSVs já medidos e o script que os resume estão em [`dados/`](../dados/README.md).

## Salvar quadros para o apontar

Para os experimentos do [apontar](../docs/apontar.md), o app salva os quadros que recebe em PNG. Os botões aparecem acima do PARAR pelo menu **(+)** > **Foto e Gravar (apontar)**; gravando, ficam sempre à vista:

| Botão | O que faz | Pasta |
|---|---|---|
| Foto | Salva o próximo quadro. Para calibrar: ~20 fotos do tabuleiro | `quadros/fotos_<início do app>_<largura>x<altura>/` |
| Gravar | Salva ~5 quadros por segundo até tocar em "Parar gravação" | `quadros/gravacao_<início>_<largura>x<altura>/` |

Em **(+)** > **Configurar câmera**, com a fonte `óculos` ou `falsos`, a escolha baixa, média ou alta troca a resolução do vídeo dos óculos (`VideoQuality` `LOW`, `MEDIUM`, `HIGH` do SDK). A resolução real aparece na linha da ponte. Só a baixa (360x640) foi medida até agora. Cada pasta tem um `quadros.csv` com arquivo, hora e tamanho. Para puxar:

```
cd mvp-gesto
adb pull /sdcard/Android/data/com.metaunitree.gestos/files/quadros .   # cria ou completa quadros/
```

## Arquivos

| Arquivo | O que faz | No Python |
|---|---|---|
| `camera/FonteDeFrames.kt` | Interface da fonte de frames e `CameraCelular` (CameraX, 640x480, imagem já girada) | `cv2.VideoCapture` |
| `camera/CameraOculos.kt` | Câmera dos óculos pelo SDK Meta DAT 1.0.1: registro no Meta AI, permissão, sessão e stream. Também os óculos falsos do MockDeviceKit | — |
| `camera/ConversorI420.kt` | Quadro dos óculos (YUV I420) -> Bitmap | — |
| `visao/ReconhecedorGesto.kt` | MediaPipe Gesture Recognizer em `LIVE_STREAM` | `recognize_for_video` |
| `visao/FiltroGesto.kt` | Filtro anti-disparo e os mapas gesto -> ação | `filtro.py`, `MAPA` |
| `rede/ClientePonte.kt` | WebSocket (OkHttp): ações, heartbeat e acks | `websockets` em `gesto_webcam.py` |
| `dados/RegistroCsv.kt` | CSV com o gesto e a confiança de cada quadro | `--log` |
| `dados/GravadorQuadros.kt` | Foto e Gravar: quadros em PNG para o apontar | `apontar_quadros.py --quadros` lê |
| `MainActivity.kt` | Liga tudo (ciclo de vida, permissões, fontes, reconhecedor e ponte) | `main()` |
| `tela/TelaPrincipal.kt` | Tela Compose (`EstadoTela`, controles, diagnóstico dos óculos e botão PARAR) | `desenhar()` |
| `tela/componentes/EsqueletoMao.kt` | Desenha os 21 pontos da mão por cima da câmera (verdes quando o gesto vale) | `desenhar()` |
| `tela/componentes/MenuFab.kt` | FAB expansível ao lado do botão PARAR | — |
| `tela/componentes/ModalCamera.kt` | Modal para escolher a fonte de vídeo (`celular`, `óculos`, `falsos`) e a resolução dos óculos | — |
| `tela/componentes/ModalOculos.kt` | Modal com ações de registro e atualização dos óculos no Meta AI | — |
| `tela/componentes/ModalPonte.kt` | Modal com o endereço WebSocket da ponte e o botão Conectar | — |

As regras do filtro e o protocolo precisam ficar iguais aos do Python ([`AGENTS.md`](../AGENTS.md#o-que-precisa-ficar-igual-em-vários-lugares)).

## Segurança

- O heartbeat (a cada 100 ms) sai do callback do MediaPipe, um por frame processado. Se a câmera ou o reconhecimento travar, o heartbeat para e a ponte para o robô em 300 ms.
- `onStop` fecha a conexão: app em segundo plano -> a ponte para o robô.
- O botão PARAR manda `parar` sem depender de gesto.
- O app só manda as ações do mapa escolhido; quem decide se executa é a ponte.

## Para quem for mexer no app

- **`ws://` sem TLS é bloqueado por padrão no Android.** Por isso o manifest tem `android:usesCleartextTraffic="true"`.
- **`LIVE_STREAM` exige horários sempre crescentes** e devolve o resultado em outra thread. O filtro usa o horário do frame, não o do callback.
- **Rotação:** o `ImageProxy` do CameraX vem com `rotationDegrees`, e a `CameraCelular` já gira o bitmap. Sem isso, a mão chega deitada e o reconhecimento cai.
- **Desempenho:** 640x480 com `STRATEGY_KEEP_ONLY_LATEST` basta; os óculos entregam ~15 fps.
- **Os callbacks do OkHttp rodam fora da thread da tela.** O estado vai por um `StateFlow` observado pela tela.
- **Rede:** celular e PC na mesma rede. Redes de instituição costumam bloquear um aparelho de falar com outro; nesse caso, use o cabo (`adb reverse`), o hotspot do celular ou um roteador próprio.
- **Documentação do SDK dos óculos para o assistente de código:** servidor MCP `https://mcp.developer.meta.com/wearables`, sem autenticação.

Referências: [Gesture Recognizer para Android](https://ai.google.dev/edge/mediapipe/solutions/vision/gesture_recognizer/android), [exemplo oficial do MediaPipe](https://github.com/google-ai-edge/mediapipe-samples/tree/main/examples/gesture_recognizer/android), [CameraX](https://developer.android.com/media/camera/camerax/analyze), [OkHttp](https://github.com/square/okhttp), [meta-wearables-dat-android](https://github.com/facebook/meta-wearables-dat-android) (app de exemplo em `samples/CameraAccess`), [MockDeviceKit](https://wearables.developer.meta.com/docs/develop/dat/mock-device-kit/).
