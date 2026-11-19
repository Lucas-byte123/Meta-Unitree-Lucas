import asyncio
import json
import math
import time
import unittest
from unittest import mock

import ponte
from ponte import Ponte, RoboMock

# tempos curtos para os testes rodarem rápido
TEMPOS = {
    "DURACAO_MOVIMENTO_S": 0.3,
    "REENVIO_MOVIMENTO_S": 0.05,
    "HEARTBEAT_TIMEOUT_S": 0.15,
    "COOLDOWN_S": 0.3,
}


class FakeWS:
    """Imita a conexão do websockets: entrega mensagens e guarda as respostas."""
    remote_address = ("teste", 0)

    def __init__(self, mensagens, intervalo=0.0):
        self.mensagens = mensagens
        self.intervalo = intervalo
        self.enviadas = []

    def __aiter__(self):
        return self._gerar()

    async def _gerar(self):
        for m in self.mensagens:
            await asyncio.sleep(self.intervalo)
            yield json.dumps(m)

    async def send(self, texto):
        self.enviadas.append(json.loads(texto))


class TestPonte(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.patches = [mock.patch.object(ponte, k, v) for k, v in TEMPOS.items()]
        for p in self.patches:
            p.start()
        self.robo = RoboMock()
        self.ponte = Ponte(self.robo)

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def nomes(self):
        return [c[0] for c in self.robo.chamadas]

    async def acao(self, acao):
        return await self.ponte.tratar({"tipo": "acao", "acao": acao, "id": "x"})

    # truques

    async def test_truque_executa(self):
        r = await self.acao("cumprimentar")
        self.assertTrue(r["ok"])
        self.assertEqual(self.robo.chamadas, [("executar", "cumprimentar")])

    async def test_acao_fora_da_lista_e_recusada(self):
        r = await self.acao("dar_cambalhota")
        self.assertFalse(r["ok"])
        self.assertIn("não permitida", r["erro"])
        self.assertEqual(self.robo.chamadas, [])

    async def test_cooldown_entre_truques(self):
        await self.acao("cumprimentar")
        r = await self.acao("sentar")
        self.assertFalse(r["ok"])
        self.assertEqual(r["erro"], "ocupado")
        await asyncio.sleep(0.35)
        self.assertTrue((await self.acao("sentar"))["ok"])

    async def test_truque_recusado_com_robo_andando(self):
        await self.acao("frente")
        r = await self.acao("cumprimentar")
        self.assertFalse(r["ok"])
        self.assertEqual(r["erro"], "em movimento")
        await self.ponte.parar()

    async def test_tipo_desconhecido(self):
        r = await self.ponte.tratar({"tipo": "dancar"})
        self.assertFalse(r["ok"])

    # movimento

    async def test_movimento_expira_sozinho(self):
        r = await self.acao("frente")
        self.assertTrue(r["ok"])
        await asyncio.sleep(0.1)
        self.assertIn(("mover", 0.2, 0.0, 0.0), self.robo.chamadas)
        await asyncio.sleep(0.4)
        self.assertEqual(self.robo.chamadas[-1], ("parar",))
        self.assertFalse(self.ponte.em_movimento())

    async def test_movimento_reenvia_enquanto_vale(self):
        await self.acao("frente")
        await asyncio.sleep(0.25)
        self.assertGreaterEqual(self.nomes().count("mover"), 3)
        await self.ponte.parar()

    async def test_renovar_nao_para_no_meio(self):
        await self.acao("frente")
        await asyncio.sleep(0.2)
        await self.acao("frente")
        await asyncio.sleep(0.2)
        self.assertNotIn("parar", self.nomes())  # 0,4 s andando sem parar
        await asyncio.sleep(0.3)
        self.assertEqual(self.robo.chamadas[-1], ("parar",))

    async def test_parar_interrompe_movimento(self):
        await self.acao("girar_esq")
        await asyncio.sleep(0.1)
        r = await self.acao("parar")
        self.assertTrue(r["ok"])
        n = len(self.robo.chamadas)
        self.assertEqual(self.robo.chamadas[-1], ("parar",))
        await asyncio.sleep(0.2)
        self.assertEqual(len(self.robo.chamadas), n)  # nenhum mover depois do parar

    async def test_parar_sempre_chega_por_ultimo(self):
        # mover lento no "SDK": o parar não pode passar na frente de um mover em andamento
        lento = self.robo.mover

        def mover_lento(*a):
            import time
            time.sleep(0.05)
            lento(*a)

        self.robo.mover = mover_lento
        await self.acao("frente")
        await asyncio.sleep(0.02)  # no meio do primeiro mover
        await self.acao("parar")
        await asyncio.sleep(0.15)
        self.assertEqual(self.robo.chamadas[-1], ("parar",))

    async def test_falha_ao_mover_manda_parar(self):
        # robô que recusa o Move (ex.: WebRTC instável): a ponte não pode só desistir em silêncio
        def mover_que_falha(*a):
            raise RuntimeError("robô recusou Move")

        self.robo.mover = mover_que_falha
        await self.acao("frente")
        await asyncio.sleep(0.1)
        self.assertEqual(self.robo.chamadas[-1], ("parar",))
        self.assertFalse(self.ponte.em_movimento())

    async def test_vigia_sobrevive_a_falha_ao_parar(self):
        def parar_que_falha():
            raise ConnectionError("sem conexão com o robô")

        self.robo.parar = parar_que_falha
        vigia = asyncio.create_task(self.ponte.vigia_heartbeat())
        try:
            await self.ponte.tratar({"tipo": "heartbeat"})
            await asyncio.sleep(0.25)  # heartbeat perdido -> parar falha
            self.assertFalse(vigia.done())  # o vigia continua de pé
        finally:
            vigia.cancel()

    async def test_mover_acima_do_limite_e_cortado(self):
        r = await self.ponte.tratar({"tipo": "mover", "vx": 2.0, "vy": -1.0, "giro": 5.0})
        self.assertTrue(r["ok"])
        self.assertTrue(r["limitado"])
        self.assertEqual((r["vx"], r["vy"], r["giro"]),
                         (ponte.VEL_MAX_LINEAR, -ponte.VEL_MAX_LINEAR, ponte.VEL_MAX_GIRO))
        await asyncio.sleep(0.05)
        self.assertIn(("mover", 0.3, -0.3, 0.6), self.robo.chamadas)
        await self.ponte.parar()

    async def test_mover_dentro_do_limite(self):
        r = await self.ponte.tratar({"tipo": "mover", "vx": 0.1})
        self.assertFalse(r["limitado"])
        self.assertEqual((r["vx"], r["vy"], r["giro"]), (0.1, 0.0, 0.0))
        await self.ponte.parar()

    async def test_mover_invalido_e_recusado(self):
        for msg in ({"vx": "rápido"}, {"vx": float("nan")}, {"giro": float("inf")}, {"vx": None}):
            r = await self.ponte.tratar({"tipo": "mover", **msg})
            self.assertFalse(r["ok"], msg)
        self.assertEqual(self.robo.chamadas, [])

    # heartbeat e conexão

    async def test_heartbeat_perdido_para_o_robo(self):
        vigia = asyncio.create_task(self.ponte.vigia_heartbeat())
        try:
            await self.ponte.tratar({"tipo": "heartbeat"})
            await self.ponte.tratar({"tipo": "mover", "vx": 0.1})
            await asyncio.sleep(0.25)  # sem heartbeat por mais de 0,15 s
            self.assertEqual(self.robo.chamadas[-1], ("parar",))
            self.assertFalse(self.ponte.em_movimento())
        finally:
            vigia.cancel()

    async def test_heartbeat_em_dia_nao_para(self):
        vigia = asyncio.create_task(self.ponte.vigia_heartbeat())
        try:
            for _ in range(5):
                await self.ponte.tratar({"tipo": "heartbeat"})
                await asyncio.sleep(0.05)
            self.assertNotIn("parar", self.nomes())
        finally:
            vigia.cancel()

    async def test_desconexao_para_o_robo(self):
        ws = FakeWS([{"tipo": "acao", "acao": "frente", "id": "a"}])
        await self.ponte.conexao(ws)
        self.assertEqual(ws.enviadas[0]["ok"], True)
        self.assertEqual(self.robo.chamadas[-1], ("parar",))
        self.assertFalse(self.ponte.em_movimento())

    def truque_lento(self, segundos=0.4):
        # como o Go2 real, que leva ~1 s para responder ao Sit (o mock registra no fim)
        rapido = self.robo.executar

        def executar_lento(acao):
            import time
            time.sleep(segundos)
            rapido(acao)

        self.robo.executar = executar_lento

    async def test_heartbeat_continua_valendo_durante_truque_lento(self):
        # bug visto no robô em 05/11/2026: o laço parava de ler o heartbeat enquanto
        # esperava o truque, o vigia mandava StopMove e o Go2 sentava e levantava
        self.truque_lento()
        msgs = ([{"tipo": "heartbeat"}, {"tipo": "acao", "acao": "sentar", "id": "s"}]
                + [{"tipo": "heartbeat"}] * 12)
        vigia = asyncio.create_task(self.ponte.vigia_heartbeat())
        try:
            ws = FakeWS(msgs, intervalo=0.05)
            await self.ponte.conexao(ws)
        finally:
            vigia.cancel()
        # o único parar é o da desconexão, depois do truque
        self.assertEqual(self.robo.chamadas, [("executar", "sentar"), ("parar",)])
        self.assertEqual([r["ok"] for r in ws.enviadas], [True])

    async def test_parar_passa_durante_truque_lento(self):
        self.truque_lento()
        ws = FakeWS([{"tipo": "acao", "acao": "sentar", "id": "s"},
                     {"tipo": "acao", "acao": "parar", "id": "p"}], intervalo=0.05)
        await self.ponte.conexao(ws)
        # o parar chegou ao robô antes de o truque terminar, e o ack dele saiu primeiro
        self.assertEqual(self.robo.chamadas[0], ("parar",))
        self.assertEqual(ws.enviadas[0]["id"], "p")
        await asyncio.sleep(0.5)  # deixa o truque terminar antes de o teste acabar

    async def test_json_invalido_responde_erro(self):
        class WSQuebrado(FakeWS):
            async def _gerar(self):
                yield "isto não é json"

        ws = WSQuebrado([])
        await self.ponte.conexao(ws)
        self.assertFalse(ws.enviadas[0]["ok"])


class TestPassoIrPara(unittest.TestCase):
    def test_alvo_a_frente_anda_reto(self):
        (vx, vy, giro), falta = ponte.passo_ir_para((0, 0, 0), (2.0, 0.0))
        self.assertEqual((vx, vy, giro), (ponte.VEL_MAX_LINEAR, 0.0, 0.0))
        self.assertAlmostEqual(falta, 2.0)

    def test_alvo_de_lado_gira_parado(self):
        (vx, vy, giro), _ = ponte.passo_ir_para((0, 0, 0), (0.0, 1.0))
        self.assertEqual(vx, 0.0)
        self.assertEqual(giro, ponte.VEL_MAX_GIRO)  # para a esquerda, no limite

    def test_chegou(self):
        comando, falta = ponte.passo_ir_para((1.0, 1.0, 0.3), (1.1, 1.05))
        self.assertIsNone(comando)
        self.assertLess(falta, ponte.IR_PARA_TOLERANCIA)

    def test_alvo_no_referencial_da_odometria(self):
        # robô em (1, 1) olhando para +y: 1 m à frente dele é (1, 2)
        x, y = ponte.alvo_na_odometria((1.0, 1.0, math.pi / 2), 1.0, 0.0)
        self.assertAlmostEqual(x, 1.0)
        self.assertAlmostEqual(y, 2.0)


class RoboSemOdometria(RoboMock):
    def odometria(self):
        return None


class RoboComOdometriaParada(RoboMock):
    """A odometria para de chegar quando `congelada` vira True (rede caiu, por exemplo)."""
    congelada = False

    def odometria(self):
        if self.congelada:
            return self._congelada
        self._congelada = super().odometria()
        return self._congelada


class TestIrPara(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tempos = {**TEMPOS, "ODOMETRIA_VELHA_S": 0.15}
        self.patches = [mock.patch.object(ponte, k, v) for k, v in tempos.items()]
        for p in self.patches:
            p.start()
        self.robo = RoboMock(escala_tempo=10)  # o robô de mentira anda 10 vezes mais rápido
        self.ponte = Ponte(self.robo)
        self.ponte.ultimo_heartbeat = time.monotonic()
        self.avisos = []

    def tearDown(self):
        for p in self.patches:
            p.stop()

    async def ir(self, x, y):
        return await self.ponte.tratar({"tipo": "ir_para", "x": x, "y": y, "id": "i"}, avisar=self.avisos.append)

    async def esperar_fim(self, prazo=3.0):
        fim = time.monotonic() + prazo
        while not self.avisos and time.monotonic() < fim:
            await asyncio.sleep(0.02)
        self.assertTrue(self.avisos, "o ir_para não terminou")
        return self.avisos[-1]

    def movers(self):
        return [c[1:] for c in self.robo.chamadas if c[0] == "mover"]

    def assert_dentro_dos_limites(self):
        for vx, vy, giro in self.movers():
            self.assertLessEqual(abs(vx), ponte.VEL_MAX_LINEAR)
            self.assertLessEqual(abs(vy), ponte.VEL_MAX_LINEAR)
            self.assertLessEqual(abs(giro), ponte.VEL_MAX_GIRO)

    async def test_chega_ao_alvo_a_frente(self):
        r = await self.ir(1.0, 0.0)
        self.assertTrue(r["ok"])
        fim = await self.esperar_fim()
        self.assertEqual((fim["tipo"], fim["id"], fim["ok"], fim["motivo"]), ("ir_para_fim", "i", True, "chegou"))
        x, y, _, _ = self.robo.odometria()
        self.assertLess(math.dist((x, y), (1.0, 0.0)), ponte.IR_PARA_TOLERANCIA + 0.05)
        self.assertEqual(self.robo.chamadas[-1], ("parar",))
        self.assertFalse(self.ponte.em_movimento())
        self.assert_dentro_dos_limites()

    async def test_alvo_de_lado_gira_antes_de_andar(self):
        await self.ir(0.3, 1.2)
        fim = await self.esperar_fim()
        self.assertEqual(fim["motivo"], "chegou")
        vx, _, giro = self.movers()[0]
        self.assertEqual(vx, 0.0)
        self.assertGreater(giro, 0)
        x, y, _, _ = self.robo.odometria()
        self.assertLess(math.dist((x, y), (0.3, 1.2)), ponte.IR_PARA_TOLERANCIA + 0.05)
        self.assert_dentro_dos_limites()

    async def test_alvo_atras(self):
        await self.ir(-1.0, -0.4)
        fim = await self.esperar_fim(prazo=5.0)
        self.assertEqual(fim["motivo"], "chegou")
        self.assert_dentro_dos_limites()

    async def test_alvos_recusados(self):
        for x, y, erro in [(3.5, 0, "longe demais"), (0.05, 0.05, "perto demais"),
                           (float("nan"), 0, "inválido"), ("ali", 0, "inválido"), (None, 1, "inválido")]:
            with self.subTest(x=x, y=y):
                r = await self.ir(x, y)
                self.assertFalse(r["ok"])
                self.assertIn(erro, r["erro"])
        self.assertEqual(self.robo.chamadas, [])

    async def test_sem_heartbeat_nao_sai(self):
        self.ponte.ultimo_heartbeat = None
        r = await self.ir(1.0, 0.0)
        self.assertFalse(r["ok"])
        self.assertIn("heartbeat", r["erro"])
        self.assertEqual(self.robo.chamadas, [])

    async def test_sem_odometria_nao_sai(self):
        self.ponte = Ponte(RoboSemOdometria())
        self.ponte.ultimo_heartbeat = time.monotonic()
        r = await self.ir(1.0, 0.0)
        self.assertFalse(r["ok"])
        self.assertIn("odometria", r["erro"])

    async def test_parar_interrompe(self):
        await self.ir(2.5, 0.0)
        await asyncio.sleep(0.1)
        r = await self.ponte.tratar({"tipo": "acao", "acao": "parar", "id": "p"})
        self.assertTrue(r["ok"])
        fim = await self.esperar_fim()
        self.assertEqual((fim["ok"], fim["motivo"]), (False, "interrompido"))
        self.assertEqual(self.robo.chamadas[-1], ("parar",))
        parado_em = self.robo.odometria()[:2]
        await asyncio.sleep(0.15)
        self.assertEqual(self.robo.odometria()[:2], parado_em)  # não andou mais

    async def test_heartbeat_perdido_interrompe(self):
        vigia = asyncio.create_task(self.ponte.vigia_heartbeat())
        try:
            await self.ir(2.5, 0.0)
            fim = await self.esperar_fim()  # ninguém renova o heartbeat
        finally:
            vigia.cancel()
        self.assertEqual(fim["motivo"], "interrompido")
        self.assertEqual(self.robo.chamadas[-1], ("parar",))
        self.assertFalse(self.ponte.em_movimento())

    async def test_odometria_que_para_de_chegar_para_o_robo(self):
        self.robo = RoboComOdometriaParada(escala_tempo=10)
        self.ponte = Ponte(self.robo)
        self.ponte.ultimo_heartbeat = time.monotonic()
        await self.ir(2.5, 0.0)
        await asyncio.sleep(0.1)
        self.robo.congelada = True
        fim = await self.esperar_fim()
        self.assertEqual((fim["ok"], fim["motivo"]), (False, "odometria"))
        self.assertEqual(self.robo.chamadas[-1], ("parar",))

    async def test_prazo_estourado_para(self):
        self.robo.escala_tempo = 0  # o robô não sai do lugar
        with mock.patch.object(ponte, "IR_PARA_PRAZO_S", 0.2):
            await self.ir(1.0, 0.0)
            fim = await self.esperar_fim()
        self.assertEqual(fim["motivo"], "prazo")
        self.assertEqual(self.robo.chamadas[-1], ("parar",))

    async def test_truque_recusado_durante_ir_para(self):
        await self.ir(2.5, 0.0)
        r = await self.ponte.tratar({"tipo": "acao", "acao": "cumprimentar"})
        self.assertFalse(r["ok"])
        self.assertEqual(r["erro"], "em movimento")
        await self.ponte.parar()

    async def test_movimento_novo_substitui_o_ir_para(self):
        await self.ir(2.5, 0.0)
        await asyncio.sleep(0.05)
        await self.ponte.tratar({"tipo": "acao", "acao": "girar_esq"})
        fim = await self.esperar_fim()
        self.assertEqual(fim["motivo"], "interrompido")
        await self.ponte.parar()

    async def test_ir_para_pela_conexao(self):
        msgs = ([{"tipo": "heartbeat"}, {"tipo": "ir_para", "x": 0.6, "y": 0.0, "id": "c"}]
                + [{"tipo": "heartbeat"}] * 20)
        ws = FakeWS(msgs, intervalo=0.05)
        await self.ponte.conexao(ws)
        self.assertEqual([(r["tipo"], r["id"], r["ok"]) for r in ws.enviadas],
                         [("ack", "c", True), ("ir_para_fim", "c", True)])
        self.assertEqual(ws.enviadas[1]["motivo"], "chegou")


class TestRoboMockOdometria(unittest.TestCase):
    def test_soma_as_velocidades(self):
        robo = RoboMock(escala_tempo=10)
        robo.mover(0.2, 0.0, 0.0)
        time.sleep(0.1)  # 1 s simulado
        robo.parar()
        x, y, giro, _ = robo.odometria()
        self.assertAlmostEqual(x, 0.2, delta=0.03)
        self.assertAlmostEqual(y, 0.0, delta=1e-9)
        time.sleep(0.05)
        self.assertAlmostEqual(robo.odometria()[0], x, delta=1e-9)  # parado não anda


if __name__ == "__main__":
    unittest.main()
