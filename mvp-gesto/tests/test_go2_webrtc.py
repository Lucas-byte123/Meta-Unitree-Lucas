import asyncio
import contextlib
import io
import json
import math
import sys
import threading
import time
import types
import unittest
from unittest import mock

import ponte
from ponte import Ponte, RoboGo2WebRTC
from tests.test_ponte import TEMPOS

# Imitação da unitree_webrtc_connect 2.2.0: só o que o backend usa.
# Os números são os de SPORT_CMD e RTC_TOPIC da biblioteca.
SPORT_CMD = {"Damp": 1001, "StopMove": 1003, "Move": 1008, "Sit": 1009, "RiseSit": 1010,
             "Hello": 1016, "Stretch": 1017}
TOPICO = "rt/api/sport/request"
TOPICO_MODO = "rt/api/motion_switcher/request"
TOPICO_ESTADO = "rt/lf/sportmodestate"
TOPICO_ESTADO_ALTA = "rt/sportmodestate"


def estado(x, y, giro):
    """Mensagem de sportmodestate, no formato do exemplo da biblioteca."""
    return {"type": "msg", "topic": TOPICO_ESTADO,
            "data": {"position": [x, y, 0.32], "imu_state": {"rpy": [0.01, -0.02, giro]}, "mode": 1}}
OK = {"data": {"header": {"status": {"code": 0}}}}


class ConexaoFalsa:
    """Grava os pedidos; `resposta`, `travar` e `estado` simulam o robô."""
    ultima = None

    def __init__(self, metodo, ip=None, aes_128_key=None, **_):
        self.metodo, self.ip, self.chave = metodo, ip, aes_128_key
        self.pedidos = []
        self.sem_resposta = []  # Move: publish_without_callback
        self.assinaturas = {}   # tópico -> callback
        self.resposta = OK
        self.travar = False
        self.estado = "connected"
        self.pc = None
        self.datachannel = types.SimpleNamespace(pub_sub=types.SimpleNamespace(
            publish_request_new=self._publicar, publish_without_callback=self._publicar_sem_resposta,
            subscribe=self._assinar))
        ConexaoFalsa.ultima = self

    async def disconnect(self):
        self.pc = None

    async def connect(self):
        self.pc = types.SimpleNamespace(connectionState=self.estado)

    def _publicar_sem_resposta(self, topico, carga):
        asyncio.get_running_loop()  # falha se chamado fora do loop do WebRTC
        self.sem_resposta.append((topico, carga))

    def _assinar(self, topico, callback):
        asyncio.get_running_loop()  # falha se chamado fora do loop do WebRTC
        self.assinaturas[topico] = callback

    async def _publicar(self, topico, opcoes):
        self.pedidos.append((topico, opcoes))
        if self.travar:
            await asyncio.sleep(3600)  # a biblioteca espera a resposta sem prazo
        return self.resposta


def biblioteca_falsa():
    m = types.ModuleType("unitree_webrtc_connect")
    m.UnitreeWebRTCConnection = ConexaoFalsa
    m.WebRTCConnectionMethod = types.SimpleNamespace(LocalAP=1, LocalSTA=2, Remote=3)
    m.RTC_TOPIC = {"SPORT_MOD": TOPICO, "MOTION_SWITCHER": TOPICO_MODO,
                   "LF_SPORT_MOD_STATE": TOPICO_ESTADO, "SPORT_MOD_STATE": TOPICO_ESTADO_ALTA}
    m.SPORT_CMD = SPORT_CMD
    return m


class TestRoboGo2WebRTC(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(sys.modules, {"unitree_webrtc_connect": biblioteca_falsa()})
        p.start()
        self.addCleanup(p.stop)
        self.robo = RoboGo2WebRTC("192.168.0.50", "chave", "sta")
        self.conn = ConexaoFalsa.ultima

    def api_ids(self):
        return [o["api_id"] for _, o in self.conn.pedidos]

    def test_conecta_com_ip_e_chave(self):
        self.assertEqual((self.conn.metodo, self.conn.ip, self.conn.chave), (2, "192.168.0.50", "chave"))

    def test_truques_viram_comandos_do_sdk(self):
        for acao, nome in [("cumprimentar", "Hello"), ("sentar", "Sit"), ("levantar", "RiseSit"), ("alongar", "Stretch")]:
            self.robo.executar(acao)
            self.assertEqual(self.conn.pedidos[-1], (TOPICO, {"api_id": SPORT_CMD[nome]}))

    def test_nunca_damp(self):
        self.assertNotIn("Damp", self.robo.acoes.values())
        self.assertNotIn(SPORT_CMD["Damp"], self.api_ids())

    def test_mover_vai_sem_esperar_resposta(self):
        self.conn.travar = True  # se o Move esperasse resposta, travaria aqui
        self.robo.mover(0.2, 0.0, -0.5)
        topico, carga = self.conn.sem_resposta[-1]
        self.assertEqual(topico, TOPICO)
        self.assertEqual(carga["header"]["identity"]["api_id"], SPORT_CMD["Move"])
        self.assertTrue(carga["header"]["policy"]["noreply"])
        self.assertEqual(json.loads(carga["parameter"]), {"x": 0.2, "y": 0.0, "z": -0.5})
        self.assertEqual(self.conn.pedidos, [])

    def test_parar_espera_resposta(self):
        self.robo.parar()
        self.assertEqual(self.conn.pedidos, [(TOPICO, {"api_id": SPORT_CMD["StopMove"]})])

    def test_robo_que_nao_responde_estoura_o_prazo(self):
        self.conn.travar = True
        with mock.patch.object(RoboGo2WebRTC, "PRAZO_S", 0.1):
            with self.assertRaises(Exception):
                self.robo.parar()

    def test_truque_usa_prazo_proprio(self):
        # o Hello passa de 2 s no robô real: o truque tem prazo maior que o StopMove
        self.assertGreater(RoboGo2WebRTC.PRAZO_TRUQUE_S, RoboGo2WebRTC.PRAZO_S)
        self.conn.travar = True
        with mock.patch.object(RoboGo2WebRTC, "PRAZO_TRUQUE_S", 0.1):
            with self.assertRaises(Exception):
                self.robo.executar("cumprimentar")

    def test_conexao_caida_e_erro(self):
        self.conn.pc.connectionState = "failed"
        with self.assertRaises(ConnectionError):
            self.robo.mover(0.1, 0, 0)
        self.assertEqual((self.conn.pedidos, self.conn.sem_resposta), ([], []))

    def test_codigo_de_erro_do_robo_e_erro(self):
        self.conn.resposta = {"data": {"header": {"status": {"code": 3203}}}}
        with self.assertRaises(RuntimeError):
            self.robo.executar("sentar")


class TestChecarGo2(unittest.TestCase):
    """checar_go2.py: conecta e lê o modo, sem nenhum comando de movimento."""

    def setUp(self):
        p = mock.patch.dict(sys.modules, {"unitree_webrtc_connect": biblioteca_falsa()})
        p.start()
        self.addCleanup(p.stop)
        self.robo = RoboGo2WebRTC("192.168.0.50")
        self.conn = ConexaoFalsa.ultima

    def test_le_o_modo_sem_mover(self):
        import checar_go2
        self.conn.resposta = {"data": {"header": {"status": {"code": 0}}, "data": json.dumps({"name": "normal"})}}
        self.assertEqual(checar_go2.ler_modo(self.robo), "normal")
        self.assertEqual(self.conn.pedidos, [(TOPICO_MODO, {"api_id": 1001})])  # só a leitura
        self.assertEqual(self.conn.sem_resposta, [])  # nenhum Move


class TestPonteComGo2WebRTC(unittest.IsolatedAsyncioTestCase):
    """A ponte inteira com o backend WebRTC (e a biblioteca falsa)."""

    def setUp(self):
        self.patches = [mock.patch.dict(sys.modules, {"unitree_webrtc_connect": biblioteca_falsa()})]
        self.patches += [mock.patch.object(ponte, k, v) for k, v in TEMPOS.items()]
        for p in self.patches:
            p.start()
        self.robo = RoboGo2WebRTC("192.168.0.50")
        self.conn = ConexaoFalsa.ultima
        self.ponte = Ponte(self.robo)

    def tearDown(self):
        for p in self.patches:
            p.stop()

    async def test_movimento_expira_com_stopmove(self):
        await self.ponte.tratar({"tipo": "acao", "acao": "frente"})
        await asyncio.sleep(0.45)  # DURACAO_MOVIMENTO_S = 0,3 nos testes
        self.assertGreaterEqual(len(self.conn.sem_resposta), 2)  # Move reenviado
        self.assertEqual(self.conn.pedidos[-1], (TOPICO, {"api_id": SPORT_CMD["StopMove"]}))

    async def test_conexao_caida_no_meio_do_movimento_nao_trava_a_ponte(self):
        await self.ponte.tratar({"tipo": "acao", "acao": "frente"})
        await asyncio.sleep(0.1)
        self.conn.pc.connectionState = "failed"
        await asyncio.sleep(0.2)
        self.assertFalse(self.ponte.em_movimento())  # a tarefa não ficou presa nem morreu calada


class TestOdometriaWebRTC(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(sys.modules, {"unitree_webrtc_connect": biblioteca_falsa()})
        p.start()
        self.addCleanup(p.stop)

    def test_sem_a_opcao_nao_assina_nada(self):
        robo = RoboGo2WebRTC("192.168.0.50")
        self.assertEqual(ConexaoFalsa.ultima.assinaturas, {})
        self.assertIsNone(robo.odometria())

    def test_com_a_opcao_assina_e_le_a_posicao(self):
        robo = RoboGo2WebRTC("192.168.0.50", odometria=True)
        conn = ConexaoFalsa.ultima
        self.assertEqual(list(conn.assinaturas), [TOPICO_ESTADO])
        self.assertIsNone(robo.odometria())  # nada chegou ainda
        conn.assinaturas[TOPICO_ESTADO](estado(1.5, -0.2, 0.7))
        x, y, giro, hora = robo.odometria()
        self.assertEqual((x, y, giro), (1.5, -0.2, 0.7))
        self.assertLess(time.monotonic() - hora, 1.0)
        self.assertEqual((conn.pedidos, conn.sem_resposta), ([], []))  # só leitura

    def test_mensagem_estranha_e_ignorada(self):
        robo = RoboGo2WebRTC("192.168.0.50", odometria=True)
        callback = ConexaoFalsa.ultima.assinaturas[TOPICO_ESTADO]
        for msg in ({}, {"data": {}}, {"data": {"position": [1.0], "imu_state": {"rpy": [0, 0, 0]}}},
                    {"data": {"position": ["x", 0, 0], "imu_state": {"rpy": [0, 0, 0]}}},
                    {"data": {"position": [float("nan"), 0, 0], "imu_state": {"rpy": [0, 0, 0]}}}):
            callback(msg)
        self.assertIsNone(robo.odometria())

    def test_ler_estado(self):
        self.assertEqual(ponte.ler_estado(estado(0.1, 0.2, -1.0)), (0.1, 0.2, -1.0))
        self.assertIsNone(ponte.ler_estado({"data": None}))


class TestLerOdometria(unittest.TestCase):
    """ler_odometria.py: assina os dois tópicos de estado e nunca manda comando."""

    def setUp(self):
        p = mock.patch.dict(sys.modules, {"unitree_webrtc_connect": biblioteca_falsa()})
        p.start()
        self.addCleanup(p.stop)

    def test_le_os_dois_topicos_sem_mandar_nada(self):
        import ler_odometria
        saida = io.StringIO()
        argv = ["ler_odometria.py", "--ip", "192.168.0.50", "--segundos", "0.6"]

        def mandar_estado():
            time.sleep(0.2)
            conn = ConexaoFalsa.ultima
            conn.assinaturas[TOPICO_ESTADO](estado(0.0, 0.0, 0.0))
            conn.assinaturas[TOPICO_ESTADO](estado(2.0, 0.0, math.pi / 2))
            conn.assinaturas[TOPICO_ESTADO_ALTA](estado(1.0, 1.0, 0.0))

        enviador = threading.Thread(target=mandar_estado)
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(saida):
            enviador.start()
            ler_odometria.main()
        enviador.join()
        conn = ConexaoFalsa.ultima
        self.assertEqual(set(conn.assinaturas), {TOPICO_ESTADO, TOPICO_ESTADO_ALTA})
        self.assertEqual((conn.pedidos, conn.sem_resposta), ([], []))
        texto = saida.getvalue()
        self.assertIn("lf: x +2.000 y +0.000 giro  +90.0 graus | andou 2.000 m, girou +90.0 graus", texto)
        self.assertIn("Nenhum comando de movimento foi enviado", texto)


if __name__ == "__main__":
    unittest.main()
