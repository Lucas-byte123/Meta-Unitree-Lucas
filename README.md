<h1 align="center">Meta Glasses × Unitree</h1>

<p align="center">
  Controlar os robôs <b>Unitree Go2</b> (comum e EDU) e <b>G1 EDU</b> com gestos de mão vistos pela câmera dos óculos <b>Ray-Ban Meta Gen 2</b>.
</p>

<p align="center">
  <img alt="status" src="https://img.shields.io/badge/status-gestos%20no%20Go2%20real-brightgreen">
  <img alt="robôs" src="https://img.shields.io/badge/robôs-Go2%20%7C%20Go2%20EDU%20%7C%20G1%20EDU-blue">
  <img alt="óculos" src="https://img.shields.io/badge/óculos-Ray--Ban%20Meta%20Gen%202-black">
  <img alt="celular" src="https://img.shields.io/badge/celular-Android-3DDC84">
</p>

---

## A ideia

Faço um gesto na frente dos óculos. O celular Android recebe o vídeo da câmera dos óculos, reconhece o gesto com MediaPipe e manda um comando para o robô.

- **Primeiro o Go2**, depois o G1.
- **Direto no robô real**, sem simulação. Para desenvolver sem o robô, a ponte tem um modo `mock`.

Em 05/11/2026, gestos vistos pelos óculos comandaram um Go2 de verdade pela primeira vez: sentar, levantar, dar a pata e parar.

## Onde quero chegar

Apontar para um ponto no chão e o Go2 andar até lá. O projeto aberto [spectacles-dimensional-os](https://github.com/V4C38/spectacles-dimensional-os) já faz algo assim com óculos Snap Spectacles:

<p align="center">
  <img src="https://media.githubusercontent.com/media/V4C38/spectacles-dimensional-os/main/assets/specs_dimos_hero.gif" alt="Snap Spectacles controlando um Unitree Go2" width="600">
  <br>
  <sub>GIF do projeto <a href="https://github.com/V4C38/spectacles-dimensional-os">spectacles-dimensional-os</a> (© 2026 spectacles-dimensional-os contributors, licença MIT). Não é deste repositório.</sub>
</p>

## Como funciona

```mermaid
flowchart TD
    A["Óculos Ray-Ban Meta Gen 2<br/>só a câmera ligada"] -->|vídeo por Bluetooth| B["Celular Android<br/>app com Meta DAT + MediaPipe"]
    B -->|"WebSocket, pelo Wi-Fi ou pelo cabo<br/>comando JSON de lista fechada"| C["Ponte Python<br/>valida, limita, para"]
    C -->|"A: ponte no PC, WebRTC pelo Wi-Fi<br/>Go2 comum e EDU"| D["Go2"]
    C -->|"B: ponte no Jetson, DDS pelo cabo interno<br/>só EDU e G1"| D
```

O caminho A é o único possível no Go2 comum, que não tem Jetson, e é o que já funcionou. O B é o destino no EDU: a ponte fica dentro do robô e usa o SDK oficial. Detalhes na [arquitetura](docs/arquitetura.md#dois-caminhos-até-o-robô).

## Estado

Atualizado em 19/11/2026. **Este é o único lugar com a situação de cada parte**; os outros documentos apontam para cá.

| Parte | Situação |
|---|---|
| Ponte (`mvp-gesto/ponte.py`) | Lista fechada de ações, limite de velocidade, movimento que expira em 1 s, parada por heartbeat e por desconexão. `ir_para` (apontar) só em `mock`. 109 testes no `mvp-gesto` |
| Caminho A: backend `go2-webrtc` | **Testado no Go2 comum em 05/11/2026** (firmware 1.1.7, modo `mcf`, sem chave AES, ponte num PC Windows): truques e `parar` funcionam. Movimento e testes de queda ainda não |
| Caminho B: backends `go2` e `g1` (SDK oficial) | Escritos, seguindo os exemplos oficiais; nunca rodaram num robô |
| Gesto pela webcam (`gesto_webcam.py`) | Testado ao vivo com a ponte em `mock` |
| App Android, câmera do celular | 4 de 4 gestos no Galaxy S25+ e no S20 FE, com a ponte em `mock` |
| App Android, câmera dos óculos | **Rodando nos Ray-Ban Meta** desde 05/11/2026: 360x640 a 15 fps, 4 de 4 gestos |
| Óculos -> Go2 de ponta a ponta | **Feito no Go2 comum em 05/11/2026:** os 4 gestos chegaram ao robô |
| Apontar com AprilTag | Código do protótipo pronto em 19/11/2026: calibração, detecção da tag, contas do alvo, `ir_para` na ponte, quadros salvos pelo app. **Testado só com imagens sintéticas e em `mock`**; nada com os óculos nem com o robô ([apontar](docs/apontar.md)) |
| Critério de pronto do reconhecimento | Falta: 9 de 10 por gesto e 5 minutos sem disparo falso |
| Voz | Protótipo do Lucas: um LLM no PC transforma fala em linguagem natural em comandos para o Go2 e responde por voz. Relato de 19/11/2026; o código ainda não está no repositório |
| Go2 EDU e G1 | Nenhuma sessão ainda |

O que falta, por trilha, está no [plano](docs/plano.md).

## Por onde começar

```
git clone <url do repositório>
```

| Para | Leia |
|---|---|
| Rodar a ponte e testar sem robô | [`mvp-gesto/`](mvp-gesto/README.md) |
| Rodar o app no celular | [`app-android/`](app-android/README.md) |
| Fazer uma sessão com o robô | [Operação](docs/operacao.md) |
| Usar um assistente de código | [`AGENTS.md`](AGENTS.md), que Claude Code, Codex e Cursor leem sozinhos |

## Mapa do repositório

| Onde | O que tem |
|---|---|
| [`docs/plano.md`](docs/plano.md) | O que falta: base comum, trilha do Go2 comum, trilha do Go2 EDU e o G1. Marcos já alcançados |
| [`docs/operacao.md`](docs/operacao.md) | Como ligar tudo (Mac, Linux e Windows), roteiro de uma sessão com o robô, montagem testada e problemas conhecidos |
| [`docs/arquitetura.md`](docs/arquitetura.md) | Como funciona: trechos e protocolos, os dois caminhos até o robô, Wi-Fi, segurança, diagramas |
| [`docs/pesquisa.md`](docs/pesquisa.md) | SDK dos óculos, comandos e simulação dos robôs, projetos parecidos, com fontes |
| [`mvp-gesto/`](mvp-gesto/) | O que roda no PC: ponte, teclado, `checar_go2`, gesto pela webcam, testes |
| [`app-android/`](app-android/) | O app Android: câmera do celular ou dos óculos -> MediaPipe -> filtro -> ponte |
| [`dados/`](dados/) | CSVs dos testes de reconhecimento e o script que os resume |
| [`AGENTS.md`](AGENTS.md) | Regras, convenções e segurança, para assistentes de código e pessoas novas |

## Principais descobertas

1. **Nenhum código roda nos óculos.** O app roda no celular e recebe o vídeo pelo [Meta Wearables DAT](https://github.com/facebook/meta-wearables-dat-android). O Meta AI é fechado, então o gesto é reconhecido no celular.
2. **No Android, câmera e microfone dos óculos juntos derrubam o vídeo** de ~15-17 fps para ~1-3 fps ([issue #159](https://github.com/facebook/meta-wearables-dat-android/issues/159)). O gesto usa só a câmera, então não é afetado.
3. **Os robôs têm comandos prontos** (`Move`, `StopMove`, `Sit`, `Hello`, `WaveHand`...) no [unitree_sdk2_python](https://github.com/unitreerobotics/unitree_sdk2_python), e pelo WebRTC do app da Unitree, com a [unitree_webrtc_connect](https://github.com/legion1581/unitree_webrtc_connect).
4. **Esses comandos não existem no simulador**, e não há política de locomoção pronta para o Go2. Por isso os testes vão direto no robô real ([pesquisa](docs/pesquisa.md#simulação)).
5. **O Jetson do Go2 EDU não tem Wi-Fi.** Para o celular falar com ele é preciso um adaptador USB; sem ele, só pelo caminho A ([arquitetura](docs/arquitetura.md#dois-caminhos-até-o-robô)).
6. **O SDK dos óculos está na 1.0.1** (09/10/2026), no Maven Central e sem token ([CHANGELOG](https://github.com/facebook/meta-wearables-dat-android/blob/main/CHANGELOG.md)).
7. **O Go2 só confirma um truque quando ele termina** (o `Hello` leva ~4,7 s) **e aceita um cliente WebRTC por vez**: com o app da Unitree aberto, a ponte não conecta (05/11/2026).
8. **Firmware do Go2 a partir do 1.1.15 exige uma chave AES por robô** no WebRTC. O Go2 comum testado está no 1.1.7 e não precisa: não atualizar ([operação](docs/operacao.md#antes-da-sessão)).

## Links principais

**Óculos**
- [meta-wearables-dat-android](https://github.com/facebook/meta-wearables-dat-android) · [meta-wearables-dat-ios](https://github.com/facebook/meta-wearables-dat-ios)
- [Mock Device Kit](https://wearables.developer.meta.com/docs/develop/dat/mock-device-kit/) · [FAQ](https://developers.meta.com/wearables/faq/)
- [MediaPipe Gesture Recognizer](https://developers.google.com/edge/mediapipe/solutions/vision/gesture_recognizer)

**Robôs**
- [unitree_sdk2_python](https://github.com/unitreerobotics/unitree_sdk2_python) · [unitree_ros2](https://github.com/unitreerobotics/unitree_ros2) · [unitree_webrtc_connect](https://github.com/legion1581/unitree_webrtc_connect)
- [unitree_mujoco](https://github.com/unitreerobotics/unitree_mujoco) · [unitree_sim_isaaclab](https://github.com/unitreerobotics/unitree_sim_isaaclab)
- [unitree_rl_gym](https://github.com/unitreerobotics/unitree_rl_gym) · [unitree_rl_lab](https://github.com/unitreerobotics/unitree_rl_lab) · [unitree_rl_mjlab](https://github.com/unitreerobotics/unitree_rl_mjlab)

**Referências**
- [spectacles-dimensional-os](https://github.com/V4C38/spectacles-dimensional-os) · [Dimensional OS](https://github.com/dimensionalOS/dimos)
- [Unitree-Go2-GestureDetection](https://github.com/lez666/Unitree-Go2-GestureDetection) · [xr_teleoperate](https://github.com/unitreerobotics/xr_teleoperate)

## Segurança

Nos testes com robô real: controle físico na mão de outra pessoa, lista fechada de comandos, parada automática se o celular cair ou o heartbeat parar, G1 no pórtico e nunca `Damp` no G1 (ele cai). Detalhes na [operação](docs/operacao.md#segurança-sempre) e na [arquitetura](docs/arquitetura.md#segurança).
