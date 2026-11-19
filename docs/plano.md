# Plano

> Atualizado em 19/11/2026. Junta o plano por semanas (12/10 a 29/10/2026) e o antigo `PENDENCIAS.md` (05/11 a 12/11/2026). A situação de cada parte está no [README](../README.md#estado); como ligar tudo e o roteiro de uma sessão com o robô, na [operação](operacao.md). Esforços e metas são estimativas.

## Como trabalhar

- **Quase tudo dá para fazer sem o robô.** O robô entra para integrar e medir, e tudo chega até ele já testado em `mock`.
- **Sessão com o robô é cara:** robô disponível, espaço livre e uma segunda pessoa com o controle físico. Cada sessão segue o [roteiro](operacao.md#roteiro-de-uma-sessão).
- **Primeiro o que tira mais incerteza com menos esforço.** Hoje, a maior incógnita é o que o Go2 faz quando o PC some no meio de um movimento.

Esforço: **P** = horas, **M** = 1 a 3 dias, **G** = uma semana ou mais.

## Uma base e duas trilhas

Quase tudo é igual para qualquer robô: óculos, app, gestos, filtro, protocolo e ponte. Muda só o último trecho, da ponte até o robô, e onde fica o vigia que para o robô.

```mermaid
flowchart LR
    BASE["Base comum<br/>óculos, app, gestos, ponte"] --> T1["Trilha 1: Go2 comum<br/>caminho A: PC + WebRTC"]
    BASE --> T2["Trilha 2: Go2 EDU<br/>caminhos A e B: Jetson + SDK"]
    T1 -.->|"o que funcionar no A<br/>deve valer no EDU"| T2
    T2 --> G1["Depois: G1"]
```

| | Trilha 1: Go2 comum | Trilha 2: Go2 EDU |
|---|---|---|
| Caminho até o robô | Só o A: ponte no PC + WebRTC | A e B: ponte no Jetson + SDK oficial (DDS) |
| Situação | 1 sessão (05/11/2026): truques e `parar` pelos óculos | Nenhuma sessão |
| Onde fica o vigia | No PC, sempre | No PC (A) ou dentro do robô (B) |
| Risco próprio | Atualizar o firmware (1.1.7 hoje, sem chave AES) | Firmware pode exigir a chave AES; adaptador Wi-Fi para o Jetson |

O EDU é um Go2 com um Jetson a mais. Então o que funcionar no comum pelo caminho A deve funcionar no EDU, faltando confirmar firmware e chave (dedução, não testada). A trilha 1 vai na frente; a trilha 2 reaproveita tudo e soma o caminho B quando houver acesso ao EDU.

## O que já foi feito

| Data | Marco |
|---|---|
| 12/10/2026 | Ponte em `mock` (lista fechada, movimento que expira, limite de velocidade, paradas) e gesto na webcam |
| 28–29/10/2026 | App Android com a câmera do celular; limiar ajustado para 0,65 / 0,55 com dados reais ([dados](../dados/README.md)) |
| 02/11/2026 | Backend `go2-webrtc` conferido com a biblioteca real; `teclado.py` com heartbeat e comandos para os testes de parada |
| **05/11/2026** | **1ª sessão: gestos vistos pelos óculos comandaram o Go2 comum** (sentar, levantar, cumprimentar, parar) |
| 12/11/2026 | Correção da ponte: truques em segundo plano, para o vigia não parar o robô no meio deles |
| 12–13/11/2026 | Agente de voz do Lucas (o Caramelo) comandou o Go2 pelo microfone do PC: fala -> Whisper -> Claude Haiku -> ações da lista fechada -> ponte, com resposta falada (Piper). Código na branch `agente-meta`, ainda fora da `main` |

## Duas linhas de trabalho

Decidido em 19/11/2026. O objetivo final é uma coisa só: **conversar com o robô e apontar para onde ele deve ir**, tudo pelos óculos. Por enquanto, as duas partes andam separadas:

| Linha | O que é | Prioridade | Detalhes |
|---|---|---|---|
| Voz pelos óculos | O Caramelo ouvindo pelo microfone dos óculos e respondendo no alto-falante deles, em modo de conversa | Primeiro | [Abaixo](#voz-pelos-óculos) |
| Apontar com AprilTag | Apontar para um ponto no chão e o Go2 ir até lá | Em paralelo, como pesquisa: quase tudo dá para fazer sem o robô | [apontar.md](apontar.md) |

Os 4 gestos de hoje bastam. **Gestos configuráveis ficam de fora.**

### Voz pelos óculos

Hoje o agente ouve pelo microfone do PC e fala pela caixa de som do PC. A proposta: **o celular vira o microfone e o alto-falante dos óculos, e o agente continua no PC.**
- O PC já é obrigatório por causa da ponte (o Go2 comum só tem o caminho A).
- No PC já estão o Whisper, o Claude e o Piper, testados no robô.
- O código novo é só o caminho do áudio entre o celular e o agente.

- [ ] `agente-meta` na `main`, com **uma ponte só**. O robô aceita um cliente WebRTC por vez (`RobotBusyError`), então o app de gestos e o agente não podem ter cada um a sua ponte. Para isso, levar o `--com-movimento` do agente para a ponte do `mvp-gesto` (decisão de quem cuida do robô).
- [ ] **Teste sem código:** óculos pareados no PC como fone Bluetooth, e o `caramelo-voz` com microfone e saída nos óculos. Mostra se o Whisper entende bem o microfone dos óculos.
- [ ] **Agente:** uma conexão WebSocket para o celular. Recebe o áudio da frase (16 kHz) e devolve o texto entendido, a fala do Caramelo (texto e áudio) e as ações executadas. Testes com um cliente falso.
- [ ] **App, "modo conversa":** segurar para falar; microfone dos óculos por Bluetooth (HFP, 16 kHz); resposta tocada nos óculos; conversa na tela; botão PARAR.
- [ ] **Medir o tempo** do fim da frase até o robô agir e até o Caramelo começar a falar. Pelos tempos que o Lucas mediu (Whisper 0,1 a 0,2 s na GPU, Claude 0,9 a 2,1 s), uns 3 s parece possível. Estimativa, não medida.
- [ ] Depois: falar sem apertar botão, com "Caramelo" para acordar.

Segurança:
- No Android, microfone e câmera dos óculos juntos derrubam o vídeo ([pesquisa](pesquisa.md#android-câmera-e-microfone-juntos-derrubam-o-vídeo)). O app tem dois modos, gestos ou conversa, um de cada vez.
- No modo conversa não há ✋. Para parar: a palavra "para", o botão PARAR e o controle físico. O movimento continua desligado nesse modo.
- Hoje a ponte só para o robô se o agente cair. Se o celular cair, o agente precisa mandar `parar` e cancelar o que estava na fila.

A pesquisar: o SDK dos óculos tem "Inputs" e "Speech" como experimentais ([pesquisa](pesquisa.md#versão-do-sdk)), e o toque nos óculos talvez sirva de botão de falar (consultar pelo MCP da Meta). E conferir se os óculos funcionam como fone Bluetooth no Android com o app aberto.

## Base comum

Vale para qualquer robô, e quase tudo se testa com a ponte em `mock`.

### Reconhecimento: critério de pronto

Com os óculos, em primeira pessoa:

- [x] Testes do filtro passando, com os mesmos casos em Python e em Kotlin.
- [x] App em segundo plano -> a ponte mostra `cliente desconectado -> parar` (28/10/2026).
- [ ] Cada gesto do mapa em pelo menos **9 de 10** tentativas. Até agora: 4 de 4, com uma tentativa de cada.
- [ ] **5 minutos** mexendo as mãos normalmente (digitando, falando) sem nenhuma ação disparada. Só 27 s feitos até agora ([dados](../dados/README.md)).
- [ ] Segurar o gesto não repete a ação; baixar a mão e repetir dispara de novo.
- [ ] ✋ dispara `parar` em ~0,2 s, e o botão PARAR funciona sem gesto.
- [ ] Tampar a câmera não derruba a conexão.
- [ ] Desligar o Wi-Fi do celular -> a ponte mostra `heartbeat perdido -> parar` ou `cliente desconectado -> parar`.
- [ ] Entender os `heartbeat perdido` sem motivo aparente (7 vezes em 05/11/2026) e as reconexões em sequência do app.

### Próximas funções

| Função | O que é | Esforço | Robô? |
|---|---|---|---|
| Voz pelos óculos | Ver [acima](#voz-pelos-óculos) | M a G | Sim, para validar |
| Apontar com AprilTag | Ver [apontar.md](apontar.md): código, o que imprimir e testar sem o robô, e as sessões com o robô | G | Sim, no fim |
| Gestos para andar | `frente`, `girar`... por gesto. Depende dos testes de queda da trilha 1 | M | Sim, para validar |
| Sem cabo | Celular falando com a ponte pelo Wi-Fi (`ws://<ip-do-PC>:8765`), com o Python liberado no firewall | P | Não |
| Latência | Filmar em câmera lenta a mão e o robô no mesmo quadro, em 10 repetições | P | Sim |
| Som de confirmação | Um som ou uma frase (o Piper do agente) no alto-falante dos óculos quando chegar o `ack` | P | Não |

## Trilha 1: Go2 comum

Caminho A: ponte no PC, WebRTC pelo Wi-Fi. É o único caminho para este robô, porque ele não tem Jetson.

### Próxima sessão: movimento e quedas

São os testes 4 a 9 do [roteiro](operacao.md#roteiro-de-uma-sessão). Antes, fixar o IP do robô no roteador.

- [ ] `frente`, `tras`, `girar_esq`, `girar_dir`: anda e para sozinho em 1 s.
- [ ] `segurar frente 3` e `parar` no meio: para na hora.
- [ ] `teste_heartbeat`: para em até 0,3 s depois de o heartbeat sumir.
- [ ] Ctrl+C no teclado no meio de um movimento: para.
- [ ] **`kill -9` na ponte no meio de um movimento:** o Go2 para sozinho? Em quanto tempo?
- [ ] **Wi-Fi do PC desligado no meio de um movimento:** o mesmo.
- [ ] Medir o tempo de cada truque (o log mostra `robô respondeu X em Y s`) e baixar o `PRAZO_TRUQUE_S` de 8 s para o necessário. Até agora: `Hello` ~4,7 s; `Sit` coube em 2 s.

**O que o resultado do `kill -9` decide:**
- **O Go2 para sozinho, e rápido:** gestos para andar ficam liberados, com cuidado, e dá para pensar em tirar o PC do caminho (abaixo).
- **O Go2 continua andando:** só movimentos curtos, com o controle físico sempre na mão. Celular direto no robô fica descartado.

### Depois

| Tarefa | Esforço | Robô? |
|---|---|---|
| Gestos para andar no robô | P | Sim |
| Latência gesto -> robô | P | Sim |
| Comparar com o código de teleoperação dos amigos, se vier | P | Não |
| `ir_para` (apontar) no robô: sessões R1 a R3 de [apontar.md](apontar.md#com-o-robô) | M | Sim |

### Pergunta em aberto: tirar o PC do caminho

No Go2 comum, a única forma de tirar o PC é o celular falar WebRTC direto com o robô. É possível, porque o app da Unitree faz isso. Mas:

- não temos um cliente WebRTC do Go2 em Kotlin (a biblioteca é Python); seria portar o protocolo, um esforço de M a G;
- as regras da ponte (lista fechada, limites, movimento que expira) teriam que ir para o app;
- se o app travar no meio de um movimento, ninguém manda `StopMove`. O `kill -9` da próxima sessão simula exatamente isso.

O ganho de latência esperado é pequeno: o salto pelo Wi-Fi leva milissegundos, e o grosso do tempo é o Bluetooth dos óculos e o 0,5 s do gesto parado. O ganho é de logística. Só vale pensar nisso se o `kill -9` passar.

## Trilha 2: Go2 EDU

Primeiro o caminho A, que reaproveita a trilha 1. Depois o caminho B, que é o destino: ponte dentro do robô, com o SDK oficial e o vigia no robô.

### Preparação

- [ ] Acesso ao Go2 EDU: onde fica e quem libera.
- [ ] Versão do firmware. Se for ≥ 1.1.15, a chave AES ([operação](operacao.md#antes-da-sessão)).
- [ ] Versão do JetPack do Jetson (`cat /etc/nv_tegra_release`, por SSH no cabo: `ssh unitree@192.168.123.18`). Define quais adaptadores Wi-Fi têm driver.
- [ ] Adaptador Wi-Fi USB para o Jetson. O TP-Link TL-WN722N funciona sem driver extra, mas só tem 2,4 GHz; um de 5 GHz é melhor por causa do Bluetooth dos óculos ([arquitetura](arquitetura.md#rede-wi-fi-do-caminho-b)).
- [ ] Roteador próprio do projeto, com senha. A rede da instituição costuma bloquear um aparelho de falar com outro.

### Caminho A no EDU

- [ ] O [roteiro](operacao.md#roteiro-de-uma-sessão) inteiro, como na trilha 1.

### Caminho B: ponte no Jetson

Nesta ordem ([como fazer](../mvp-gesto/README.md#caminho-b-ponte-no-jetson-sdk-oficial)):

1. SSH no Jetson pelo cabo, instalar o `unitree_sdk2_python`, e o Go2 dá a pata a partir de um script.
2. Adaptador Wi-Fi no Jetson (conectado antes de ligar o robô), Jetson no roteador com `sudo nmtui`, IP fixo.
3. Ponte `--robo go2` no Jetson e `teclado.py` no PC, pelo Wi-Fi.

- [ ] O Go2 dá a pata pelo script.
- [ ] O PC alcança a ponte em `ws://<ip-wifi-do-jetson>:8765`.
- [ ] O roteiro inteiro repetido com a ponte no Jetson.
- [ ] Desligar o Wi-Fi do PC ou do celular no meio de um movimento: o Go2 para, porque agora o vigia está no robô.
- [ ] O app conectado direto na ponte do Jetson, sem PC.

## Depois: G1

- Mesma montagem do caminho B, no Jetson do G1 (conferir se ele tem Wi-Fi). Conferir também se a biblioteca WebRTC suporta o G1.
- Sempre no pórtico nos primeiros testes e **nunca `Damp`**.

- [ ] Gestos do mapa do G1 (`cumprimentar`, `high_five`, `palmas`) executados no pórtico.
- [ ] Todos os testes de parada repetidos no G1.

## Modelo de report semanal

```markdown
## Semana N — dd/mm

**Avancei:** o que ficou pronto, em uma ou duas frases.
**Evidência:** link do vídeo, número medido ou teste passando.
**Aprendi:** o que mudou no entendimento (ex.: "o robô para sozinho 1 s depois que a ponte cai").
**Bloqueios:** o que depende de outra pessoa ou de equipamento.
**Próxima semana:** a entrega planejada, e se precisa do robô.
```
