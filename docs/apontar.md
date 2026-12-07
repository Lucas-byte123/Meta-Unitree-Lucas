# Apontar com AprilTag

> Escrito em 19/11/2026. O código das fases 0 a 4 e da parte do app da fase 1 ficou pronto no mesmo dia, **testado só com imagens sintéticas e em `mock`**: nada com os óculos nem com o robô. O desenho geral está na [arquitetura](arquitetura.md#apontar-e-o-go2-ir-até-lá); o lugar desta linha no projeto, no [plano](plano.md#duas-linhas-de-trabalho).

## A ideia

Uma AprilTag (marcador impresso que a câmera localiza em 3D) vai nas costas do Go2. Quem usa os óculos aponta para um ponto no chão. A câmera dos óculos vê, no mesmo quadro, a tag e a ponta do dedo:

1. a pose da tag dá a posição do robô e o plano do chão (a tag fica paralela ao chão, numa altura conhecida);
2. uma reta sai da câmera, passa pela ponta do dedo e cruza o chão: esse é o alvo;
3. o alvo, no referencial do robô, vai para a ponte como `{"tipo":"ir_para","x":..,"y":..}`;
4. a ponte leva o robô até lá, corrigindo pela odometria dele, com os mesmos limites de velocidade e as mesmas paradas de sempre.

O alvo aparece na tela do celular antes de o robô sair, e ele só sai depois de um gesto de confirmação.

## Em três partes

| Parte | Precisa do robô? | Onde está |
|---|---|---|
| Código | Não. Tudo é testado em `mock` e com quadros gravados | [Código](#código) |
| Imprimir e testar sem o robô | Não. Uma caixa com a tag faz o papel do Go2 | [Sem o robô](#sem-o-robô) |
| Testar com o robô | Sim, em 3 sessões curtas | [Com o robô](#com-o-robô) |

Ordem e dependências:

```mermaid
flowchart LR
    F0["0. Imprimir<br/>tags e tabuleiro"] --> F2
    F1["1. App salva quadros<br/>e troca a resolução"] --> F2["2. Câmera: resolução,<br/>alcance, calibração"]
    F2 --> F3["3. Alvo no chão<br/>com a caixa"]
    F4["4. ir_para na ponte<br/>em mock"]
    F3 --> R1["Sessão R1<br/>odometria e tag no robô"]
    F4 --> R1
    Q["Testes de movimento e queda<br/>(trilha 1)"] --> R2
    R1 --> R2["Sessão R2<br/>ir_para pelo teclado"]
    F3 --> F5["5. Modo apontar<br/>no app"]
    R2 --> R3["Sessão R3<br/>tudo junto"]
    F5 --> R3
```

As fases 0 a 4 não precisam do robô, e a 4 pode andar em paralelo com as outras.

## Código

### Python, no `mvp-gesto/`

Protótipo de tudo no PC, em cima de quadros gravados dos óculos. Usa o mesmo ambiente virtual do `mvp-gesto` (o OpenCV dele já detecta AprilTag `36h11`, conferido em 19/11/2026 no OpenCV 5.1). Como usar: [README do mvp-gesto](../mvp-gesto/README.md#apontar-com-apriltag-sem-o-robô).

| Arquivo | O que faz | Testes (19/11/2026) |
|---|---|---|
| `gerar_impressao.py` | Tags e tabuleiro ChArUco em PDF, uma página por folha (A4 e A3) a 300 dpi, com régua de 10 cm | A tag e o tabuleiro gerados são detectados; tamanho do quadrado e da folha conferidos |
| `calibrar.py` | Fotos do tabuleiro -> parâmetros da câmera (`camera_<largura>x<altura>.json`) e erro de reprojeção | Tabuleiro renderizado em 12 poses com câmera conhecida: recupera fx e fy com erro abaixo de 2 % |
| `geometria.py` | Só contas, sem OpenCV: pose da tag -> plano do chão; reta pela mira -> ponto no chão; tag -> robô; altura da câmera (conferência: ~1,6 m com a pessoa em pé) | Cenas sintéticas: recupera o ponto exato; reta acima do horizonte e tag virada não dão alvo |
| `tags.py` | Detecta a tag (`cv2.aruco`), calcula a pose (`SOLVEPNP_IPPE_SQUARE`) e transforma pixel em reta, com a distorção da lente | Tag renderizada a ~2 m: distância com erro abaixo de 3 %, alvo a menos de 10 cm |
| `apontar_quadros.py` | Tag + ponta do indicador (MediaPipe) ou centro da imagem -> alvo, em quadros do app, vídeo ou webcam. Desenha e grava CSV; o resumo dá o alvo mediano e o desvio | Pasta de quadros sintéticos pela linha de comando |
| `ler_odometria.py` | Conecta no Go2 por WebRTC e **só lê** a posição e o giro, nos dois tópicos de estado, com mensagens por segundo de cada um | Biblioteca falsa: assina os dois tópicos e não manda nenhum comando |

O `pupil-apriltags` (experimento E8) ainda não entrou: só vale instalar se o `cv2.aruco` se sair mal nos quadros reais.

**O que a simulação já sugere** (câmera ideal de 640x480 e fx = 500, sem ruído nem borrão, então o real vai ser pior):

| Pessoa até a tag | Tag | Lado da tag na imagem | Erro do alvo |
|---|---|---|---|
| ~2 m | 16 cm | ~36 px | 0 a 4 cm |
| ~3 m | 16 cm | ~26 px | 10 a 20 cm: a inclinação da tag sai com erro de ~2,5 graus |
| ~3 m | 10 cm | — | Não detectada |

O erro cresce rápido com a distância, e o que pesa é a inclinação da tag, não a distância até ela. Por isso o E2 e o E7 vêm antes de tudo.

### Ponte (`ponte.py`)

Mudança na ponte passa por quem cuida do robô. O protocolo mudou junto no `ponte.py`, na `docs/arquitetura.md` e no `ClientePonte.kt`.

| O quê | Como ficou |
|---|---|
| Mensagem | `{"tipo":"ir_para","id":..,"x":..,"y":..}`, em metros, no referencial do robô (x para a frente, y para a esquerda). Resposta: `ack` na hora e, quando acaba, `{"tipo":"ir_para_fim","id":..,"ok":..,"motivo":..,"restante":..}`, com motivo `chegou`, `interrompido`, `prazo`, `odometria` ou `erro` |
| Recusa | Alvo a mais de 3 m ou a menos de 15 cm; sem heartbeat; truque em andamento; sem odometria recente |
| Controle | Gira parado se o alvo está a mais de 20 graus de lado; senão anda, corrigindo o rumo. Velocidade proporcional ao que falta, sempre cortada em 0,3 m/s e 0,6 rad/s. Um `Move` a cada 0,1 s, pela mesma fila do `mover` |
| Paradas | `parar`, heartbeat perdido, cliente desconectado ou outro movimento interrompem na hora. Também param: 20 s de prazo e odometria sem posição nova há 0,5 s |
| Odometria no mock | O `RoboMock` soma as velocidades recebidas e vira um robô de mentira com posição e giro |
| Odometria no Go2 | `--odometria` assina o tópico `rt/lf/sportmodestate` (posição e giro no formato do exemplo da biblioteca). Sem a opção, nada muda no backend que já foi testado no robô. Um filtro tira do log as mensagens de estado, que seriam dezenas por segundo |
| `teclado.py` | `ir 1.0 0.5` |
| Testes | 15 da ponte (chega à frente, de lado e atrás; recusas; interrupção por parar, heartbeat, odometria, prazo e movimento novo; pela conexão), 4 do odometria no WebRTC, 1 do `ler_odometria.py`, 3 do teclado |

O que muda em segurança: até agora, todo movimento parava sozinho em 1 s se o cliente não o renovasse. O `ir_para` anda vários segundos sem renovação do cliente; quem garante que alguém continua no controle é o heartbeat (por isso ele é obrigatório), mais o prazo e a distância máxima. Se a ponte morrer no meio (`kill -9`), ninguém manda `StopMove`: é a mesma pergunta em aberto dos testes de queda da trilha 1, e o `ir_para` só vai ao robô depois deles. Quando a ponte ganhar o `--com-movimento` do agente, o `ir_para` deve ficar atrás dele também.

### App Android

| Tarefa | Situação | O que faz |
|---|---|---|
| Salvar quadros | Feito em 19/11/2026, compilado e com testes; **ainda não rodado no celular** | Botões Foto (um quadro, para a calibração) e Gravar (~5 por segundo), no menu (+) > Foto e Gravar, em PNG, numa pasta por resolução. Copiar para o PC com `adb pull` ([README do app](../app-android/README.md#salvar-quadros-para-o-apontar)) |
| Escolher a resolução | Idem | Baixa, média e alta em (+) > Configurar câmera, com a fonte `óculos` ou `falsos` (`VideoQuality` `LOW`, `MEDIUM` e `HIGH` do SDK 1.0.1, conferido no pacote). A linha da ponte mostra a resolução real. Só a baixa foi medida: 360x640 a 15 fps, em 05/11/2026 |
| Modo apontar | Fase 5, depois do E5 | Detecção da tag e as contas no celular (OpenCV para Android, que tem o mesmo módulo; conferir quanto ele aumenta o APK). Desenha a tag, a reta e o alvo; trava o alvo; espera a confirmação; manda o `ir_para` e mostra o progresso |
| Testes das contas | Fase 5 | As contas da `geometria.py` portadas para Kotlin, com os mesmos casos de teste, como já é feito com o filtro |

## Sem o robô

### O que imprimir e separar

| Item | Para quê | Cuidados |
|---|---|---|
| Tag `36h11`, id 0, em 3 tamanhos: quadrado preto de 10, 13 e 16 cm (páginas 2 a 4 do `impressao_A4.pdf`) | Descobrir o menor tamanho que funciona (E2). Uma de 20 cm não cabe em A4 com a borda branca; está no `impressao_A3.pdf`, se um dia precisar | Papel fosco, sem brilho. Imprimir em "tamanho real", sem "ajustar à página". **Medir o quadrado preto com régua** depois de imprimir: é essa medida que vai no código |
| Tags `36h11`, ids 1 a 3, de 16 cm (páginas 5 a 7; podem esperar) | Plano B: alvos fixos no chão, se apontar com o dedo não der precisão | Mesmos cuidados |
| Tabuleiro ChArUco 6x4, quadrados de 4 cm (página 1 do `impressao_A4.pdf`) | Calibrar a câmera dos óculos. Quem tiver A3 pode usar o 9x6 do `impressao_A3.pdf` (`--tabuleiro A3` no `calibrar.py`) | Colado numa placa **plana e rígida**; medir o quadrado depois de impresso |
| Placas rígidas (papelão grosso ou foam board) e cola ou fita dupla face | Deixar tags e tabuleiro planos | Papel ondulado estraga a pose |
| Trena de 5 m, régua e fita crepe | Medir distâncias e marcar uma grade no chão, de 50 em 50 cm | — |
| Uma caixa com a altura das costas do Go2 em pé | O "Go2 de papelão": a tag vai em cima dela, na horizontal | Medir a altura no robô antes, ou usar uma estimativa e corrigir depois |
| Óculos, celular, cabo USB e PC | Gravar quadros e rodar o protótipo | — |
| Uma sala com uns 4 m livres e chão plano | Alvos entre 1 e 3 m | — |

### Experimentos

| # | Experimento | Como | Mede | Decide |
|---|---|---|---|---|
| E1 | Resolução e fps | `LOW`, `MEDIUM` e `HIGH`, 1 minuto cada, com os gestos ligados | Resolução real e fps | Que resolução usar |
| E2 | Alcance da tag | Tag deitada sobre a caixa; pessoa em pé a 1, 2, 3 e 4 m; 3 tamanhos; 30 quadros por ponto | % de quadros com a tag detectada | Tamanho da tag e distância máxima. Proposta de critério: 90 % ou mais a 3 m |
| E3 | Calibração | ~20 quadros do tabuleiro, de ângulos diferentes, na resolução escolhida | Erro de reprojeção | Se a calibração serve. Regra prática: abaixo de 0,5 px |
| E4 | Distância até a tag | Tag na caixa a 1, 2 e 3 m, medidos com trena | Erro da distância calculada | Critério de pronto: abaixo de 5 % |
| E5 | Alvo no chão | 10 alvos marcados com fita entre 1 e 3 m; apontar cada um com o dedo e depois mirar com o centro da imagem | Erro entre o alvo calculado e o marcado | Dedo ou centro da imagem. Critério de pronto: erro médio abaixo de 30 cm |
| E6 | Gesto de apontar em primeira pessoa | Apontar para o chão 20 vezes | Quantas vezes o MediaPipe diz `Pointing_Up` | Se dá para usar a categoria ou se é melhor ler os pontos da mão (indicador esticado, outros dedos dobrados) |
| E7 | Tag deitada nas costas ou em pé | Repetir o E2 com a tag inclinada ou num cubo com tags em várias faces | % detectado a 3 m | Como montar a tag no robô |
| E8 | Detector | `cv2.aruco` e `pupil-apriltags` nos mesmos quadros do E2 e do E4 | % detectado, erro e tempo por quadro | Qual detector usar |

### Fontes de erro já previstas (dedução, a medir)

- **Paralaxe entre o olho e a câmera.** Quem aponta alinha o olho, o dedo e o alvo, mas a câmera fica na armação, a alguns centímetros do olho. A reta que a conta usa sai da câmera, não do olho. Com o dedo a 0,5 m e o alvo a 3 m, o erro fica perto de 5 vezes a distância entre o olho e a câmera: com 5 cm, uns 25 cm. Saídas: braço bem esticado (o fator cai), uma correção medida por pessoa, ou mirar com o centro da imagem. O E5 mede isso.
- **Tag vista de lado.** De pé, a tag deitada nas costas do robô é vista cada vez mais de lado conforme o robô se afasta. O E2 e o E7 medem até onde isso funciona.
- **Altura das costas.** As contas supõem o robô em pé. Sentado, a tag fica mais baixa e o alvo sai errado. Por isso o `ir_para` só vale com o robô em pé.
- **Quadro tremido.** A 15 fps, mexer a cabeça borra o quadro. O alvo é travado depois de o dedo ficar parado um tempo (como os gestos, que pedem 0,5 s) e não muda durante a confirmação.
- **Tudo no mesmo quadro.** A tag, o dedo e o alvo precisam aparecer juntos. Na prática, o robô fica na frente de quem aponta.

## Com o robô

### Antes de qualquer sessão

- [ ] **Testes de movimento e de queda da trilha 1 feitos** ([plano](plano.md#próxima-sessão-movimento-e-quedas)). O `Move` ainda nunca rodou no robô, e o `ir_para` depende dele.
- [ ] As fases 2 e 3 fechadas: tamanho da tag escolhido e erro do alvo medido com a caixa.
- [ ] `ir_para` passando todos os testes em `mock`.
- [ ] Suporte da tag: placa rígida e fina, presa nas costas com velcro, abraçadeiras ou fita dupla face, nivelada, sem cobrir sensores. Medir a altura da tag e a distância dela até o centro do robô: essas duas medidas vão para o código.

### O que levar

Além do de sempre ([operação](operacao.md#antes-da-sessão)): Go2, controle físico com uma segunda pessoa, PC com a ponte e IP fixo. Para esta linha:
- a tag no suporte;
- trena e fita crepe;
- um celular extra para filmar de cima ou de lado;
- área livre de pelo menos 4 x 4 m, com chão plano.

### Sessões

| Sessão | O robô anda? | O que fazer | Pronto quando |
|---|---|---|---|
| **R1: odometria e tag** | Só pelo controle | `ler_odometria.py` enquanto alguém anda 2 m em linha reta e gira 90° pelo controle; comparar com a trena. Depois, o robô parado com a tag: repetir o E4 e o E5 com o robô de verdade no lugar da caixa | A odometria chega pelo WebRTC e erra pouco em 2 m; o alvo erra parecido com o que errava na caixa |
| **R2: `ir_para` pelo teclado** | Sim | `ir 0.5 0`, depois 1 m, 2 m e alvos de lado. `parar` no meio; heartbeat perdido no meio; `kill -9` na ponte no meio | Chega a menos de 20 cm do alvo; para em todas as interrupções |
| **R3: tudo junto** | Sim | Óculos -> apontar -> alvo na tela -> confirmar -> robô vai. ✋ no meio do caminho | Critérios abaixo |

### Critério de pronto

- [ ] Com o robô parado, distância até a tag com erro abaixo de **5 %** entre 1 e 3 m.
- [ ] **10 alvos** no chão, entre 1 e 3 m: erro médio abaixo de **30 cm**. Vale primeiro com a caixa, depois com o robô.
- [ ] A tela mostra o alvo antes de o robô sair, e sem o gesto de confirmação ele não sai.
- [ ] O Go2 chega a menos de **20 cm** do alvo em 5 tentativas.
- [ ] `parar` no meio do caminho interrompe o `ir_para`.

## Decisões em aberto

| Decisão | Opções | Quem decide |
|---|---|---|
| Resolução do vídeo | `LOW`, `MEDIUM` ou `HIGH` | E1 e E2 |
| Tag | Tamanho; deitada nas costas ou num cubo | E2 e E7 |
| Mira | Ponta do dedo ou centro da imagem | E5 |
| Detector | `cv2.aruco` ou `pupil-apriltags` | E8 |
| Malha do `ir_para` | Pela odometria do robô, ou sem ela (andar o tempo calculado) | R1 |
| Como entrar no modo apontar e confirmar | Para começar: botão na tela entra no modo, 👍 confirma, ✋ sempre para | E6 |

## Depois: junto com o agente

O objetivo final é uma coisa só: falar com o Caramelo e apontar ao mesmo tempo ("Caramelo, vai ali"). A voz entraria no lugar do botão e da confirmação. O obstáculo conhecido: no Android, o microfone dos óculos por Bluetooth junto com a câmera derruba o vídeo ([pesquisa](pesquisa.md#android-câmera-e-microfone-juntos-derrubam-o-vídeo)). O SDK 1.0.1 já tem o áudio dentro do stream da câmera (`audioCodec` no `StreamConfiguration`, conferido no pacote; beta segundo a Meta), que pode resolver isso. Testar quando as duas linhas estiverem de pé.
