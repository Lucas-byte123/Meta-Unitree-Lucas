"""Ponte WebSocket -> robô Unitree (MVP "um gesto, uma ação").

Recebe mensagens JSON do celular (ou dos clientes de teste no laptop) e chama
o SDK da Unitree. É também o filtro de segurança: só aceita ações conhecidas,
limita a velocidade, faz todo movimento expirar e para o robô se o cliente sumir.

Uso:
    python3 ponte.py --robo mock                 # sem robô, só imprime
    python3 ponte.py --robo go2 --iface eth0
    python3 ponte.py --robo g1  --iface eth0
    UNITREE_AES_128_KEY=... python3 ponte.py --robo go2-webrtc --ip 192.168.x.y   # caminho A, Wi-Fi
    python3 ponte.py --robo go2-webrtc --ip 192.168.x.y --odometria   # lê a posição do robô (ir_para)

Protocolo (uma mensagem JSON por frame WebSocket):
    {"tipo": "acao", "acao": "cumprimentar", "id": "abc123"}
    {"tipo": "acao", "acao": "frente"}            # anda por DURACAO_MOVIMENTO_S
    {"tipo": "acao", "acao": "parar"}
    {"tipo": "mover", "vx": 0.2, "vy": 0, "giro": 0}   # velocidade livre, com limite
    {"tipo": "ir_para", "x": 1.2, "y": -0.3, "id": "def456"}
        # vai até o ponto do chão, em m, no referencial do robô (x para a frente, y para a
        # esquerda), corrigindo pela odometria. Precisa de heartbeat; parar interrompe.
    {"tipo": "heartbeat"}
Resposta:
    {"tipo": "ack", "id": "abc123", "ok": true, "acao": "cumprimentar"}
    {"tipo": "ir_para_fim", "id": "def456", "ok": true, "motivo": "chegou", "restante": 0.09}
        # depois do ack do ir_para, quando ele acaba. motivo: chegou, interrompido (parar,
        # heartbeat perdido, outro movimento), prazo, odometria (parou de chegar) ou erro
"""
import argparse
import asyncio
import concurrent.futures
import json
import logging
import math
import os
import random
import threading
import time

log = logging.getLogger("ponte")

COOLDOWN_S = 3.0             # tempo mínimo entre dois truques (não vale para movimento nem parar)
HEARTBEAT_TIMEOUT_S = 0.3    # sem heartbeat por esse tempo -> StopMove
DURACAO_MOVIMENTO_S = 1.0    # todo movimento para sozinho se não for renovado
REENVIO_MOVIMENTO_S = 0.1    # reenvia o comando de velocidade enquanto o movimento vale
VEL_MAX_LINEAR = 0.3         # m/s, vale para vx e vy
VEL_MAX_GIRO = 0.6           # rad/s

VEL_PADRAO = 0.2
GIRO_PADRAO = 0.5
MOVIMENTOS = {
    "frente": (VEL_PADRAO, 0.0, 0.0),
    "tras": (-VEL_PADRAO, 0.0, 0.0),
    "girar_esq": (0.0, 0.0, GIRO_PADRAO),
    "girar_dir": (0.0, 0.0, -GIRO_PADRAO),
}

# ir_para (apontar, docs/apontar.md): o robô vai sozinho até um ponto, corrigindo pela
# odometria, com os mesmos limites de velocidade. Testado só em mock.
IR_PARA_DIST_MAX = 3.0                  # m; alvo mais longe é recusado
IR_PARA_TOLERANCIA = 0.15               # m; mais perto que isso, chegou
IR_PARA_PRAZO_S = 20.0                  # passou disso, desiste e para
IR_PARA_ANGULO_MAX = math.radians(20)   # alvo mais de lado que isso: gira parado antes de andar
IR_PARA_GANHO_LINEAR = 0.8              # m/s por m que falta (cortado em VEL_MAX_LINEAR)
IR_PARA_GANHO_GIRO = 1.5                # rad/s por rad de erro (cortado em VEL_MAX_GIRO)
ODOMETRIA_VELHA_S = 0.5                 # sem posição nova do robô por esse tempo -> parar


def limitar(vx, vy, giro):
    """Corta as velocidades nos limites. Devolve (vx, vy, giro, foi_limitado)."""
    def corta(v, m):
        return max(-m, min(m, v))
    novo = (corta(vx, VEL_MAX_LINEAR), corta(vy, VEL_MAX_LINEAR), corta(giro, VEL_MAX_GIRO))
    return (*novo, novo != (vx, vy, giro))


def alvo_na_odometria(odometria, x, y):
    """Ponto (x, y) no referencial do robô agora -> mesmo ponto no referencial da odometria."""
    ox, oy, giro = odometria[:3]
    c, s = math.cos(giro), math.sin(giro)
    return ox + c * x - s * y, oy + s * x + c * y


def passo_ir_para(odometria, alvo):
    """Um passo do controle do ir_para: gira para o alvo e anda reto, corrigindo o rumo.

    Devolve ((vx, vy, giro), distância que falta), ou (None, distância) se já chegou.
    """
    x, y, giro_robo = odometria[:3]
    ex, ey = alvo[0] - x, alvo[1] - y
    c, s = math.cos(giro_robo), math.sin(giro_robo)
    frente, lado = c * ex + s * ey, -s * ex + c * ey  # o que falta, no referencial do robô
    falta = math.hypot(frente, lado)
    if falta <= IR_PARA_TOLERANCIA:
        return None, falta
    angulo = math.atan2(lado, frente)
    vx = 0.0 if abs(angulo) > IR_PARA_ANGULO_MAX else IR_PARA_GANHO_LINEAR * falta
    vx, vy, giro, _ = limitar(vx, 0.0, IR_PARA_GANHO_GIRO * angulo)
    return (vx, vy, giro), falta


def ler_estado(msg):
    """(x, y, giro) de uma mensagem de rt/sportmodestate, ou None se ela não tem isso.

    Formato do exemplo de sportmodestate da biblioteca (data.position e data.imu_state.rpy);
    ainda não visto no nosso Go2 (docs/apontar.md, sessão R1).
    """
    try:
        dados = msg["data"]
        x, y = float(dados["position"][0]), float(dados["position"][1])
        giro = float(dados["imu_state"]["rpy"][2])
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (x, y, giro)):
        return None
    return x, y, giro


class RoboMock:
    TRUQUES = {"cumprimentar", "sentar", "levantar", "alongar", "high_five", "palmas", "soltar_braco"}

    def __init__(self, escala_tempo=1.0):
        self.chamadas = []  # usado pelos testes
        # odometria de mentira: soma as velocidades recebidas. escala_tempo > 1 acelera (testes).
        self.escala_tempo = escala_tempo
        self._trava = threading.Lock()
        self._pose = (0.0, 0.0, 0.0)
        self._vel = (0.0, 0.0, 0.0)
        self._t = time.monotonic()

    def _integrar(self):
        with self._trava:
            agora = time.monotonic()
            dt = (agora - self._t) * self.escala_tempo
            self._t = agora
            (x, y, giro), (vx, vy, w) = self._pose, self._vel
            passos = max(1, int(dt / 0.01))  # passos curtos: a curva sai redonda
            h = dt / passos
            for _ in range(passos):
                x += (vx * math.cos(giro) - vy * math.sin(giro)) * h
                y += (vx * math.sin(giro) + vy * math.cos(giro)) * h
                giro += w * h
            self._pose = (x, y, giro)

    def odometria(self):
        """(x, y, giro, hora em que foi lida) desde que a ponte começou."""
        self._integrar()
        return (*self._pose, time.monotonic())

    def executar(self, acao):
        self.chamadas.append(("executar", acao))
        log.info("[mock] executaria: %s", acao)

    def mover(self, vx, vy, giro):
        self._integrar()
        self._vel = (vx, vy, giro)
        if not self.chamadas or self.chamadas[-1] != ("mover", vx, vy, giro):
            log.info("[mock] Move(vx=%.2f, vy=%.2f, giro=%.2f)", vx, vy, giro)
        self.chamadas.append(("mover", vx, vy, giro))

    def parar(self):
        self._integrar()
        self._vel = (0.0, 0.0, 0.0)
        self.chamadas.append(("parar",))
        log.info("[mock] StopMove")


class RoboGo2:
    def __init__(self, iface):
        from unitree_sdk2py.core.channel import ChannelFactoryInitialize
        from unitree_sdk2py.go2.sport.sport_client import SportClient

        ChannelFactoryInitialize(0, iface)
        self.c = SportClient()
        self.c.SetTimeout(10.0)
        self.c.Init()
        self.acoes = {
            "cumprimentar": self.c.Hello,   # dá a pata
            "sentar": self.c.Sit,
            "levantar": self.c.RiseSit,
            "alongar": self.c.Stretch,
        }
        self.TRUQUES = set(self.acoes)

    def executar(self, acao):
        self.acoes[acao]()

    def mover(self, vx, vy, giro):
        self.c.Move(vx, vy, giro)

    def parar(self):
        self.c.StopMove()


class RoboG1:
    def __init__(self, iface):
        from unitree_sdk2py.core.channel import ChannelFactoryInitialize
        from unitree_sdk2py.g1.arm.g1_arm_action_client import G1ArmActionClient, action_map
        from unitree_sdk2py.g1.loco.g1_loco_client import LocoClient

        ChannelFactoryInitialize(0, iface)
        self.loco = LocoClient()
        self.loco.SetTimeout(10.0)
        self.loco.Init()
        self.braco = G1ArmActionClient()
        self.braco.SetTimeout(10.0)
        self.braco.Init()
        m = action_map
        self.acoes = {
            "cumprimentar": lambda: self.loco.WaveHand(),
            "high_five": lambda: self.braco.ExecuteAction(m["high five"]),
            "palmas": lambda: self.braco.ExecuteAction(m["clap"]),
            "soltar_braco": lambda: self.braco.ExecuteAction(m["release arm"]),
        }
        self.TRUQUES = set(self.acoes)

    def executar(self, acao):
        self.acoes[acao]()

    def mover(self, vx, vy, giro):
        self.loco.Move(vx, vy, giro)

    def parar(self):
        # Nunca Damp aqui: no G1 o Damp tira o torque e o humanoide cai.
        self.loco.StopMove()


class RoboGo2WebRTC:
    """Go2 pelo Wi-Fi, com a biblioteca unitree_webrtc_connect (caminho A, ponte no laptop).

    A biblioteca é assíncrona (aiortc) e a ponte chama o robô de forma síncrona, de
    outras threads. Então a conexão vive num loop de eventos próprio, numa thread
    separada. Dois cuidados com a versão 2.2.0 da biblioteca:
    - ela espera a resposta do robô sem prazo; aqui todo comando tem PRAZO_S;
    - ela não marca a conexão como caída quando o WebRTC falha; aqui o estado da
      conexão é conferido antes de cada comando.
    Move vai sem esperar resposta (policy noreply), como no exemplo sportmode_mcf da
    biblioteca e no SDK WebRTC da Unitree: é reenviado a cada 0,1 s. Truques e
    StopMove esperam a resposta, com prazo. Os api_id usados são iguais nos modos
    normal e MCF (firmware >= 1.1.7).
    Testado no robô em 05/11/2026 (Go2 comum, firmware 1.1.7, modo mcf): truques e
    StopMove. O Move e a odometria (odometria=True) ainda não foram testados no robô.
    """
    PRAZO_S = 2.0          # resposta de StopMove e do envio de Move
    # O Go2 (firmware 1.1.7, modo mcf) só responde ao truque quando acaba: o Hello
    # passou de 2 s no robô em 05/11/2026 (o Sit coube). O tempo real fica no log.
    PRAZO_TRUQUE_S = 8.0
    PRAZO_CONEXAO_S = 30.0
    # Tópico da posição do robô. A biblioteca tem este e o SPORT_MOD_STATE (mais frequente);
    # qual usar sai da sessão R1 (ler_odometria.py mede os dois).
    TOPICO_ODOMETRIA = "LF_SPORT_MOD_STATE"

    def __init__(self, ip=None, chave_aes=None, modo="sta", odometria=False):
        from unitree_webrtc_connect import RTC_TOPIC, SPORT_CMD, UnitreeWebRTCConnection, WebRTCConnectionMethod

        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop.run_forever, name="webrtc", daemon=True).start()
        metodo = WebRTCConnectionMethod.LocalAP if modo == "ap" else WebRTCConnectionMethod.LocalSTA
        # firmware >= 1.1.15 exige a chave AES do robô (unitree-fetch-aes-key)
        self.conn = UnitreeWebRTCConnection(metodo, ip=ip, aes_128_key=chave_aes)
        self._rodar(self.conn.connect(), self.PRAZO_CONEXAO_S)
        self._topicos = RTC_TOPIC
        self._topico = RTC_TOPIC["SPORT_MOD"]
        self._cmd = SPORT_CMD
        # mesmos truques do RoboGo2; Damp nunca (o robô desaba)
        self.acoes = {"cumprimentar": "Hello", "sentar": "Sit", "levantar": "RiseSit", "alongar": "Stretch"}
        self.TRUQUES = set(self.acoes)
        self._odometria = None
        if odometria:
            self.assinar(self.TOPICO_ODOMETRIA, self._ao_receber_estado)

    def assinar(self, nome_topico, callback):
        """Assina um tópico de estado do robô (só leitura). callback(msg) roda na thread do WebRTC."""
        self._conferir_conexao()
        topico = self._topicos[nome_topico]

        async def assinar():  # o canal do aiortc só pode ser usado de dentro do loop dele
            self.conn.datachannel.pub_sub.subscribe(topico, callback)

        self._rodar(assinar(), self.PRAZO_S)

    def _ao_receber_estado(self, msg):
        estado = ler_estado(msg)
        if estado is not None:
            self._odometria = (*estado, time.monotonic())

    def odometria(self):
        """(x, y, giro, hora em que chegou), ou None se a odometria não foi assinada ou não chegou."""
        return self._odometria

    def _rodar(self, corotina, prazo):
        futuro = asyncio.run_coroutine_threadsafe(asyncio.wait_for(corotina, prazo), self._loop)
        return futuro.result(prazo + 1.0)

    def _conferir_conexao(self):
        pc = self.conn.pc
        if pc is None or pc.connectionState != "connected":
            raise ConnectionError(f"WebRTC sem conexão com o robô ({pc.connectionState if pc else 'fechada'})")

    def _enviar(self, nome, parametro=None, prazo=None):
        self._conferir_conexao()
        opcoes = {"api_id": self._cmd[nome]}
        if parametro is not None:
            opcoes["parameter"] = parametro
        inicio = time.monotonic()
        resposta = self._rodar(self.conn.datachannel.pub_sub.publish_request_new(self._topico, opcoes),
                               prazo or self.PRAZO_S)
        log.info("robô respondeu %s em %.2f s", nome, time.monotonic() - inicio)
        try:
            codigo = resposta["data"]["header"]["status"]["code"]
        except (KeyError, TypeError):
            return  # resposta sem status: não dá para conferir
        if codigo != 0:
            raise RuntimeError(f"robô recusou {nome} (código {codigo})")

    def executar(self, acao):
        self._enviar(self.acoes[acao], prazo=self.PRAZO_TRUQUE_S)

    def mover(self, vx, vy, giro):
        self._conferir_conexao()
        carga = {
            "header": {
                "identity": {"id": int(time.time() * 1000) % 2147483648 + random.randint(0, 1000),
                             "api_id": self._cmd["Move"]},
                "policy": {"priority": 0, "noreply": True},
            },
            "parameter": json.dumps({"x": vx, "y": vy, "z": giro}),
            "binary": [],
        }

        async def publicar():  # o canal do aiortc só pode ser usado de dentro do loop dele
            self.conn.datachannel.pub_sub.publish_without_callback(self._topico, carga)

        self._rodar(publicar(), self.PRAZO_S)

    def parar(self):
        self._enviar("StopMove")


class Ponte:
    def __init__(self, robo):
        self.robo = robo
        self.ultimo_truque = -math.inf
        self.ultimo_heartbeat = None
        self.truque_em_andamento = asyncio.Lock()
        self.movimento = None  # tarefa que mantém o movimento atual e o faz expirar
        # mover e parar passam por uma fila de uma thread só, para chegarem ao robô
        # na ordem em que foram pedidos (um mover atrasado nunca chega depois do parar)
        self._fila_movimento = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        self._envios = set()  # avisos que saem depois do ack (fim do ir_para)

    async def _na_fila(self, fn, *args):
        await asyncio.get_running_loop().run_in_executor(self._fila_movimento, fn, *args)

    def acoes_validas(self):
        return set(self.robo.TRUQUES) | set(MOVIMENTOS) | {"parar"}

    def em_movimento(self):
        return self.movimento is not None and not self.movimento.done()

    async def parar(self):
        if self.em_movimento():
            self.movimento.cancel()
        self.movimento = None
        await self._na_fila(self.robo.parar)

    async def _manter_movimento(self, vx, vy, giro):
        fim = time.monotonic() + DURACAO_MOVIMENTO_S
        try:
            while time.monotonic() < fim:
                await self._na_fila(self.robo.mover, vx, vy, giro)
                await asyncio.sleep(REENVIO_MOVIMENTO_S)
        except asyncio.CancelledError:
            return  # outro movimento ou um parar assumiu
        except Exception:
            log.exception("falha ao mover -> parar")
            self.movimento = None
            try:
                await self._na_fila(self.robo.parar)
            except Exception:
                log.exception("falha também ao parar: use o controle físico")
            return
        log.info("movimento expirou -> parar")
        self.movimento = None
        await self._na_fila(self.robo.parar)

    def _iniciar_movimento(self, vx, vy, giro):
        if self.em_movimento():
            self.movimento.cancel()  # renovação: o novo comando substitui o anterior
        self.movimento = asyncio.create_task(self._manter_movimento(vx, vy, giro))

    async def tratar(self, msg, avisar=None):
        """Trata uma mensagem e devolve o ack. `avisar(resposta)` manda mensagens que saem
        depois do ack (o fim do ir_para); None nos testes que não precisam delas."""
        tipo = msg.get("tipo")
        mid = msg.get("id")
        if tipo == "heartbeat":
            self.ultimo_heartbeat = time.monotonic()
            return None
        if tipo == "mover":
            return await self._tratar_mover(msg, mid)
        if tipo == "ir_para":
            return self._tratar_ir_para(msg, mid, avisar)
        if tipo != "acao":
            return {"tipo": "ack", "id": mid, "ok": False, "erro": "tipo desconhecido"}

        acao = msg.get("acao")
        if acao == "parar":  # prioridade máxima, sem cooldown
            await self.parar()
            return {"tipo": "ack", "id": mid, "ok": True, "acao": acao}
        if acao not in self.acoes_validas():
            return {"tipo": "ack", "id": mid, "ok": False, "erro": f"ação não permitida: {acao}"}
        if self.truque_em_andamento.locked():
            return {"tipo": "ack", "id": mid, "ok": False, "erro": "ocupado"}

        if acao in MOVIMENTOS:
            vx, vy, giro, _ = limitar(*MOVIMENTOS[acao])
            self._iniciar_movimento(vx, vy, giro)
            return {"tipo": "ack", "id": mid, "ok": True, "acao": acao}

        # truque (dar a pata, sentar...): espera o cooldown e não roda com o robô andando
        if self.em_movimento():
            return {"tipo": "ack", "id": mid, "ok": False, "erro": "em movimento"}
        if time.monotonic() - self.ultimo_truque < COOLDOWN_S:
            return {"tipo": "ack", "id": mid, "ok": False, "erro": "ocupado"}
        async with self.truque_em_andamento:
            self.ultimo_truque = time.monotonic()
            log.info("executando %s", acao)
            await asyncio.to_thread(self.robo.executar, acao)
        return {"tipo": "ack", "id": mid, "ok": True, "acao": acao}

    async def _tratar_mover(self, msg, mid):
        try:
            v = [float(msg.get(k, 0.0)) for k in ("vx", "vy", "giro")]
        except (TypeError, ValueError):
            return {"tipo": "ack", "id": mid, "ok": False, "erro": "velocidade inválida"}
        if not all(math.isfinite(x) for x in v):
            return {"tipo": "ack", "id": mid, "ok": False, "erro": "velocidade inválida"}
        if self.truque_em_andamento.locked():
            return {"tipo": "ack", "id": mid, "ok": False, "erro": "ocupado"}
        vx, vy, giro, limitado = limitar(*v)
        if limitado:
            log.warning("velocidade pedida %s cortada para %s", v, (vx, vy, giro))
        self._iniciar_movimento(vx, vy, giro)
        return {"tipo": "ack", "id": mid, "ok": True, "acao": "mover",
                "vx": vx, "vy": vy, "giro": giro, "limitado": limitado}

    def _odometria_recente(self):
        od = getattr(self.robo, "odometria", lambda: None)()
        if od is None or time.monotonic() - od[3] > ODOMETRIA_VELHA_S:
            return None
        return od

    def _tratar_ir_para(self, msg, mid, avisar):
        def recusa(erro):
            return {"tipo": "ack", "id": mid, "ok": False, "erro": erro}

        try:
            x, y = float(msg.get("x")), float(msg.get("y"))
        except (TypeError, ValueError):
            return recusa("alvo inválido")
        if not (math.isfinite(x) and math.isfinite(y)):
            return recusa("alvo inválido")
        distancia = math.hypot(x, y)
        if distancia > IR_PARA_DIST_MAX:
            return recusa(f"alvo longe demais ({distancia:.2f} m; máximo {IR_PARA_DIST_MAX:.1f} m)")
        if distancia <= IR_PARA_TOLERANCIA:
            return recusa("alvo perto demais: o robô já está lá")
        # o ir_para dura vários segundos sem o cliente renovar nada: quem garante que alguém
        # ainda está no controle é o heartbeat. Sem ele, não sai.
        if self.ultimo_heartbeat is None:
            return recusa("ir_para precisa de heartbeat")
        if self.truque_em_andamento.locked():
            return recusa("ocupado")
        od = self._odometria_recente()
        if od is None:
            return recusa("sem odometria recente do robô (go2-webrtc: ligue a ponte com --odometria)")
        alvo = alvo_na_odometria(od, x, y)
        if self.em_movimento():
            self.movimento.cancel()  # o ir_para substitui o movimento atual
        self.movimento = asyncio.create_task(self._ir_para(alvo, mid, avisar))
        log.info("ir_para x=%.2f y=%.2f (%.2f m)", x, y, distancia)
        return {"tipo": "ack", "id": mid, "ok": True, "acao": "ir_para", "x": x, "y": y,
                "distancia": round(distancia, 3)}

    async def _ir_para(self, alvo, mid, avisar):
        inicio = time.monotonic()
        falta = None
        try:
            while True:
                od = self._odometria_recente()
                if od is None:
                    motivo = "odometria"
                    break
                comando, falta = passo_ir_para(od, alvo)
                if comando is None:
                    motivo = "chegou"
                    break
                if time.monotonic() - inicio > IR_PARA_PRAZO_S:
                    motivo = "prazo"
                    break
                await self._na_fila(self.robo.mover, *comando)
                await asyncio.sleep(REENVIO_MOVIMENTO_S)
        except asyncio.CancelledError:
            # parar, heartbeat perdido ou outro movimento: quem cancelou cuida do robô
            self._avisar_fim(avisar, mid, "interrompido", falta)
            return
        except Exception:
            log.exception("falha no ir_para -> parar")
            motivo = "erro"
        log.info("ir_para acabou: %s -> parar", motivo)
        self.movimento = None
        try:
            await self._na_fila(self.robo.parar)
        except Exception:
            log.exception("falha também ao parar: use o controle físico")
        self._avisar_fim(avisar, mid, motivo, falta)

    @staticmethod
    def _avisar_fim(avisar, mid, motivo, falta):
        if avisar:
            avisar({"tipo": "ir_para_fim", "id": mid, "ok": motivo == "chegou", "motivo": motivo,
                    "restante": None if falta is None else round(falta, 3)})

    async def _parar_sem_derrubar(self):
        # o vigia e o fim da conexão não podem morrer se o robô não responder ao parar
        try:
            await self.parar()
        except Exception:
            log.exception("falha ao parar o robô: use o controle físico")

    async def vigia_heartbeat(self):
        # Só age se algum cliente já mandou heartbeat (ações discretas funcionam sem ele).
        while True:
            await asyncio.sleep(0.05)
            if self.ultimo_heartbeat and time.monotonic() - self.ultimo_heartbeat > HEARTBEAT_TIMEOUT_S:
                log.warning("heartbeat perdido -> parar")
                self.ultimo_heartbeat = None
                await self._parar_sem_derrubar()

    async def _mandar(self, ws, resp):
        try:
            await ws.send(json.dumps(resp, ensure_ascii=False))
        except Exception:
            log.warning("não deu para mandar %s (cliente saiu?)", resp.get("tipo"))

    def _mandar_depois(self, ws, resp):
        tarefa = asyncio.get_running_loop().create_task(self._mandar(ws, resp))
        self._envios.add(tarefa)
        tarefa.add_done_callback(self._envios.discard)

    async def _responder(self, ws, msg):
        try:
            resp = await self.tratar(msg, avisar=lambda r: self._mandar_depois(ws, r))
        except Exception as e:  # erro do SDK
            log.exception("falha")
            # TimeoutError tem str() vazio: manda o tipo para o erro não chegar em branco
            resp = {"tipo": "ack", "ok": False, "erro": str(e) or type(e).__name__}
        if resp:
            await self._mandar(ws, resp)

    async def conexao(self, ws):
        log.info("cliente conectado: %s", ws.remote_address)
        # Truques esperam a resposta do robô (o Go2 leva ~1 s para responder ao Sit).
        # Rodam à parte, para o laço continuar lendo heartbeat e "parar" enquanto isso:
        # antes, o vigia via o heartbeat sumir no meio do truque e mandava StopMove,
        # o que fazia o Go2 sentar e levantar em seguida (visto no robô em 05/11/2026).
        truques = set()
        try:
            async for bruto in ws:
                try:
                    msg = json.loads(bruto)
                except json.JSONDecodeError:
                    log.warning("mensagem não é JSON: %.80r", bruto)
                    await ws.send(json.dumps({"tipo": "ack", "ok": False, "erro": "JSON inválido"}))
                    continue
                if isinstance(msg, dict) and msg.get("tipo") == "acao" and msg.get("acao") in self.robo.TRUQUES:
                    tarefa = asyncio.create_task(self._responder(ws, msg))
                    truques.add(tarefa)
                    tarefa.add_done_callback(truques.discard)
                else:
                    await self._responder(ws, msg)
        finally:
            log.info("cliente desconectado -> parar")
            self.ultimo_heartbeat = None
            await self._parar_sem_derrubar()


class SemEstadoDoRoboNoLog(logging.Filter):
    """A biblioteca WebRTC registra cada mensagem recebida. Com a posição do robô assinada,
    isso viraria dezenas de linhas por segundo; este filtro esconde só essas."""

    def filter(self, registro):
        return not (registro.msg == "Received message on data channel: %s"
                    and "sportmodestate" in str(registro.args)[:300])


async def main():
    import websockets

    ap = argparse.ArgumentParser()
    ap.add_argument("--robo", choices=["mock", "go2", "g1", "go2-webrtc"], default="mock")
    ap.add_argument("--iface", default="eth0", help="interface da rede 192.168.123.x (go2, g1)")
    ap.add_argument("--ip", help="IP do Go2 no Wi-Fi (go2-webrtc no modo sta)")
    ap.add_argument("--modo", choices=["sta", "ap"], default="sta",
                    help="go2-webrtc: sta = robô e laptop no mesmo roteador; ap = laptop no Wi-Fi do robô")
    ap.add_argument("--odometria", action="store_true",
                    help="go2-webrtc: lê a posição do robô, que o ir_para precisa (não testado no robô)")
    ap.add_argument("--porta", type=int, default=8765)
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if a.odometria:
        for h in logging.getLogger().handlers:
            h.addFilter(SemEstadoDoRoboNoLog())

    if a.robo == "go2-webrtc" and a.modo == "sta" and not a.ip:
        ap.error("--robo go2-webrtc no modo sta precisa de --ip")
    robo = {
        "mock": lambda: RoboMock(),
        "go2": lambda: RoboGo2(a.iface),
        "g1": lambda: RoboG1(a.iface),
        # a chave vem do ambiente, não da linha de comando (que aparece no ps e no histórico)
        "go2-webrtc": lambda: RoboGo2WebRTC(a.ip, os.environ.get("UNITREE_AES_128_KEY"), a.modo,
                                            odometria=a.odometria),
    }[a.robo]()
    ponte = Ponte(robo)
    asyncio.create_task(ponte.vigia_heartbeat())
    async with websockets.serve(ponte.conexao, "0.0.0.0", a.porta):
        log.info("ponte ouvindo em ws://0.0.0.0:%d (robô: %s)", a.porta, a.robo)
        await asyncio.Future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
