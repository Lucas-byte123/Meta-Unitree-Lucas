"""Testes do agente.py contra a ponte de verdade (RoboMock), por WebSocket, com LLM falso."""
import asyncio
import json
import tempfile
import threading
import unittest
from unittest import mock

import websockets

import ponte
from agente import Agente, e_parada
from cerebro import Cerebro
from tests.test_cerebro import LLMFalso, cfg

PALAVRAS = cfg()["palavras_parar"]


class TestPalavraDeParar(unittest.TestCase):
    def test_para_em_qualquer_forma(self):
        for frase in ("PARA!", "pára", "Caramelo, pare agora", "stop", "para de sentar", "olha para mim"):
            self.assertTrue(e_parada(frase, PALAVRAS), frase)

    def test_nao_confunde_palavras_parecidas(self):
        for frase in ("senta", "dá a pata", "parabéns Caramelo", "comparar", "preparado?"):
            self.assertFalse(e_parada(frase, PALAVRAS), frase)


class LLMLento(LLMFalso):
    """Segura a resposta até o teste liberar (para mandar 'para' enquanto o LLM pensa)."""

    def __init__(self, *respostas):
        super().__init__(*respostas)
        self.liberar = threading.Event()

    def gerar(self, *args, **kwargs):
        self.liberar.wait(5)
        return super().gerar(*args, **kwargs)


class TestAgenteComPonte(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.patches = [mock.patch.object(ponte, "COOLDOWN_S", 0.2)]
        for p in self.patches:
            p.start()
        self.robo = ponte.RoboMock()
        self.ponte = ponte.Ponte(self.robo)                       # padrão: sem movimento
        self.vigia = asyncio.create_task(self.ponte.vigia_heartbeat())
        self.servidor = await websockets.serve(self.ponte.conexao, "localhost", 0)
        porta = self.servidor.sockets[0].getsockname()[1]
        self.ws = await websockets.connect(f"ws://localhost:{porta}")
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = cfg(intervalo_truques_s=0.25, prazo_ack_s=2.0, log=f"{self.tmp.name}/log.jsonl")
        self.saida = []

    def agente(self, llm):
        self.a = Agente(self.cfg, Cerebro(self.cfg, llm), self.ws, escrever=self.saida.append)
        self.fundo = [asyncio.create_task(self.a.heartbeat()), asyncio.create_task(self.a.ler_respostas())]
        return self.a

    async def asyncTearDown(self):
        for tarefa in getattr(self, "fundo", []):
            tarefa.cancel()
        await self.ws.close()
        self.servidor.close()
        await self.servidor.wait_closed()
        self.vigia.cancel()
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def executadas(self):
        return [c[1] if c[0] == "executar" else c[0] for c in self.robo.chamadas]

    async def test_sequencia_vai_em_ordem_com_ack(self):
        a = self.agente(LLMFalso({"fala": "Lá vai!", "acoes": ["cumprimentar", "sentar"]}))
        await a.tratar_linha("dá a pata e depois senta")
        await a.esperar_turno()
        self.assertEqual(self.executadas(), ["cumprimentar", "sentar"])
        self.assertEqual(a.postura, "sentado")
        with open(self.cfg["log"], encoding="utf-8") as f:
            registro = json.loads(f.readline())
        self.assertEqual([x["ok"] for x in registro["acks"]], [True, True])

    async def test_para_nao_chama_o_llm(self):
        llm = LLMFalso()
        a = self.agente(llm)
        await a.tratar_linha("PARA, Caramelo!")
        self.assertEqual(llm.chamadas, [])
        self.assertEqual(self.executadas(), ["parar"])

    async def test_para_enquanto_o_llm_pensa_descarta_a_resposta(self):
        llm = LLMLento({"fala": "Sentando!", "acoes": ["sentar"]})
        a = self.agente(llm)
        await a.tratar_linha("senta")
        await asyncio.sleep(0.1)
        await a.tratar_linha("pare")
        llm.liberar.set()
        await asyncio.sleep(0.3)
        self.assertEqual(self.executadas(), ["parar"])            # o "sentar" atrasado nunca sai

    async def test_para_no_meio_da_sequencia_cancela_o_resto(self):
        a = self.agente(LLMFalso({"fala": "Ok!", "acoes": ["sentar", "levantar", "cumprimentar"]}))
        self.cfg["intervalo_truques_s"] = 0.6
        await a.tratar_linha("senta, levanta e dá a pata")
        await asyncio.sleep(0.3)                                  # sentar feito, esperando o intervalo
        await a.tratar_linha("para")
        await asyncio.sleep(0.8)
        self.assertEqual(self.executadas(), ["sentar", "parar"])

    async def test_falha_do_robo_cancela_o_resto(self):
        self.robo.TRUQUES = {"sentar"}                            # cumprimentar não existe neste robô
        a = self.agente(LLMFalso({"fala": "Ok!", "acoes": ["cumprimentar", "sentar"]}))
        await a.tratar_linha("pata e senta")
        await a.esperar_turno()
        self.assertEqual(self.executadas(), [])
        self.assertTrue(any("falhou" in s for s in self.saida))

    async def test_llm_fora_do_ar_nao_mexe_o_robo(self):
        a = self.agente(LLMFalso(*[RuntimeError("503")] * len(self.cfg["modelos"])))
        await a.tratar_linha("senta")
        await a.esperar_turno()
        self.assertEqual(self.executadas(), [])

    async def test_conversa_sem_acao(self):
        a = self.agente(LLMFalso({"fala": "O CEIA é da UFG!", "acoes": []}))
        await a.tratar_linha("o que é o CEIA?")
        await a.esperar_turno()
        self.assertEqual(self.executadas(), [])

    async def test_heartbeat_mantem_a_ponte_armada(self):
        self.agente(LLMFalso())
        await asyncio.sleep(0.3)
        self.assertIsNotNone(self.ponte.ultimo_heartbeat)
        self.assertNotIn(("parar",), self.robo.chamadas)


if __name__ == "__main__":
    unittest.main()


class GravadorFalso:
    def __init__(self, pcm):
        self.pcm, self.gravando = pcm, False

    def iniciar(self):
        self.gravando = True

    def parar(self):
        self.gravando = False
        return self.pcm


class TestVoz(TestAgenteComPonte):
    def agente_com_voz(self, llm, texto, segundos_de_audio=1.0):
        self.a = Agente(self.cfg, Cerebro(self.cfg, llm), self.ws, escrever=self.saida.append,
                        gravador=GravadorFalso(b"\x01\x00" * int(16000 * segundos_de_audio)),
                        transcritor=lambda pcm: (texto, 0.9, 0.1))
        self.fundo = [asyncio.create_task(self.a.heartbeat()), asyncio.create_task(self.a.ler_respostas())]
        return self.a

    async def test_fala_vira_acao(self):
        a = self.agente_com_voz(LLMFalso({"fala": "Sentei!", "acoes": ["sentar"]}), "Caramelo, senta")
        await a.alternar_gravacao()
        await a.alternar_gravacao()
        await a.esperar_turno()
        self.assertEqual(self.executadas(), ["sentar"])

    async def test_para_falado_nao_chama_o_llm(self):
        llm = LLMFalso()
        a = self.agente_com_voz(llm, "Para!")
        await a.alternar_gravacao()
        await a.alternar_gravacao()
        self.assertEqual(llm.chamadas, [])
        self.assertEqual(self.executadas(), ["parar"])

    async def test_enter_sem_querer_e_silencio_nao_fazem_nada(self):
        llm = LLMFalso()
        for texto, segundos in (("senta", 0.1), ("", 1.0)):
            a = self.agente_com_voz(llm, texto, segundos)
            await a.alternar_gravacao()
            await a.alternar_gravacao()
        self.assertEqual((llm.chamadas, self.executadas()), ([], []))


class FalaFalsa:
    def __init__(self):
        self.falas, self.paradas = [], 0

    def falar(self, texto):
        self.falas.append(texto)

    def parar(self):
        self.paradas += 1


class TestFala(TestAgenteComPonte):
    async def test_fala_a_resposta_e_para_corta(self):
        fala = FalaFalsa()
        self.a = Agente(self.cfg, Cerebro(self.cfg, LLMFalso({"fala": "Sentei!", "acoes": ["sentar"]})), self.ws,
                        escrever=self.saida.append, fala=fala)
        self.fundo = [asyncio.create_task(self.a.heartbeat()), asyncio.create_task(self.a.ler_respostas())]
        await self.a.tratar_linha("senta")
        await self.a.esperar_turno()
        await asyncio.sleep(0.1)
        self.assertEqual(fala.falas, ["Sentei!"])
        antes = fala.paradas
        await self.a.tratar_linha("para")
        self.assertGreater(fala.paradas, antes)
        self.assertEqual(len(fala.falas), 1)                       # "para" não fala nada


class TestFalaPiper(unittest.TestCase):
    """Piper de verdade (modelos/ fica fora do Git), com a saída de som trocada por uma lista."""

    def test_sintetiza_e_parar_durante_a_sintese_nao_toca(self):
        import os
        cfg_ = cfg()["fala"]
        if not os.path.exists(cfg_["voz_onnx"]):
            self.skipTest("voz do Piper não baixada")
        from fala import Fala
        tocadas = []
        f = Fala(cfg_["voz_onnx"], cfg_["pronuncia"], tocar=lambda a, t: tocadas.append((len(a), t)),
                 parar=lambda: None)
        f.falar("Au au! O CEIA é da UFG.")
        self.assertEqual(len(tocadas), 1)
        self.assertGreater(tocadas[0][0], tocadas[0][1])           # mais de 1 s de áudio
        original = f.sintetizar
        f.sintetizar = lambda texto: (f.parar(), original(texto))[1]   # parar chega no meio da síntese
        f.falar("Isso não deve tocar.")
        self.assertEqual(len(tocadas), 1)
