# Agente Caramelo

> Atualizado em 19/11/2026. Código em [`agente/`](../agente/), instruções de uso no [README dele](../agente/README.md).

## Para que serve

O objetivo do projeto continua o mesmo: comandar o Go2 pelos óculos Ray-Ban Meta, e um dia apontar para um ponto no chão e ele ir até lá. O agente é uma segunda forma de falar com o robô, ao lado dos gestos: **falar com o cachorro pelo microfone dos óculos e ouvir a resposta dele no alto-falante dos óculos**.

Hoje o agente já comanda o Go2 real, mas a voz entra pelo microfone do PC e sai pela caixa de som do PC. **Falta colocar os óculos nesse caminho.**

## O que já funciona

```
você fala ou digita no PC -> [tem "para"? -> parar direto, sem LLM]
   -> agente.py -> Claude Haiku: {"fala", "acoes": [lista fechada]} -> confere de novo
   -> ponte.py (valida, recusa movimento, heartbeat) -> WebRTC -> Go2
   -> fala.py (Piper) -> caixa de som do PC
```

| Data | Onde | Resultado |
|---|---|---|
| 12/11/2026 | Windows 11, RTX 5060 Ti, Go2 comum (firmware 1.1.7) | Voz no microfone do PC → Go2: `sentar`, `levantar`, `cumprimentar`, `parar` |
| 13/11/2026 | Ubuntu 22.04 sem GPU, Go2 no IP `10.0.0.198` | Texto e voz → Go2: as mesmas ações, todas confirmadas pelo robô; perguntas sobre o CEIA respondidas sem ação |

Tempos medidos no log de 13/11/2026: o Claude Haiku responde em 0,9 a 2,1 s.

**Não testado:** andar e girar (a ponte do agente recusa movimento sem `--com-movimento`), o agente com os óculos.

## Próximo passo: os óculos no agente

```mermaid
flowchart TD
    A["Óculos<br/>microfone"] -->|"Bluetooth"| B["Celular Android<br/>ou PC"]
    B -->|"áudio ou texto"| C["PC: agente.py<br/>Whisper + Claude"]
    C -->|"ações JSON"| D["PC: ponte.py<br/>valida, limita, para"]
    D -->|WebRTC| E["Go2"]
    C -->|"fala do Caramelo"| B
    B -->|"Bluetooth"| F["Óculos<br/>alto-falante"]
```

Caminhos possíveis, do mais simples ao mais completo. **Nenhum foi testado ainda.**

| Caminho | Como | A favor | Contra |
|---|---|---|---|
| 1. Óculos pareados direto no PC | Os óculos viram um fone Bluetooth do PC (microfone HFP + alto-falante); o agente só escolhe essa entrada e saída (`voz.microfone`, `fala.saida`) | Quase nenhum código novo | Não sabemos se os óculos aceitam parear com o PC como fone; sem celular, sem câmera |
| 2. App Android repassa o áudio | O app pega o microfone dos óculos pelo celular e manda o áudio ao agente por WebSocket; a fala do Caramelo volta e toca nos óculos | Usa o app que já existe e já conversa com os óculos | Código novo no app e no agente |
| 3. App Android transcreve | O reconhecedor de fala do Android vira texto no celular; só texto vai ao agente | Menos dados pela rede | Reconhecimento do Android pode errar mais que o Whisper; a fala do Caramelo ainda precisa voltar como áudio |

Limites que já conhecemos ([pesquisa](pesquisa.md#android-câmera-e-microfone-juntos-derrubam-o-vídeo)):
- Microfone dos óculos: Bluetooth HFP, 16 kHz mono. O Whisper do agente já trabalha em 16 kHz.
- No Android, **microfone e câmera dos óculos juntos derrubam o vídeo** para 1 a 3 fps ([issue #159](https://github.com/facebook/meta-wearables-dat-android/issues/159)). Voz e gestos ao mesmo tempo vão disputar o Bluetooth; no começo, um modo de cada vez.
- Alto-falante: A2DP para áudio bom, HFP para voz, e os dois concorrem.

## Decisões

| Tema | Decisão | Por quê |
|---|---|---|
| Onde fica | Pasta `agente/` com ponte própria, separada do `mvp-gesto` | Não mexe nos gestos que já funcionam; unificar as pontes fica para depois |
| Base | Padrões do `teleop-g1-agent` (AKCIT-RL, privado), sem ROS 2 nem Docker. Por isso este repositório é privado | O Go2 comum fala WebRTC, não DDS |
| Robô | Movimento desligado por padrão na ponte do agente (`--com-movimento` libera) | Segunda camada de segurança além da lista do LLM |
| LLM | `claude-haiku-5-5` principal (1 a 3 s); Gemini de reserva | Gemini grátis: 20 pedidos/dia por modelo, muitos erros 503 |
| Persona | Caramelo, o cachorro robô do CEIA, com os fatos do CEIA/AKCIT | — |
| "Para" | Vai direto à ponte, sem LLM, e corta fala e sequência | Regra de segurança do [AGENTS.md](../AGENTS.md) |
| Fala → texto | faster-whisper `small`, local; `dispositivo: auto` (GPU se houver) | Local e rápido; roda nos dois PCs |
| Texto → fala | Piper `pt_BR-faber-medium`, local, na saída padrão do sistema | Mesma voz do G1 |

## Pegadinhas

| Problema | Solução |
|---|---|
| Gemini recusa `""` em enum e prazo menor que 10 s | Já tratado no `cerebro.py`; o SDK precisa de `api_version="v1beta"` |
| Claude Haiku 5.5 com temperatura fora do padrão | Erro 400; não passar temperatura |
| Whisper na GPU no Windows | Precisa dos pacotes `nvidia-cublas-cu12` e `nvidia-cudnn-cu12` no caminho (`voz.preparar_cuda`) |
| `RobotBusyError` | Fechar o app da Unitree no celular (forçar parada) |
| Chave da API | Só no `agente/.env`, fora do git |
