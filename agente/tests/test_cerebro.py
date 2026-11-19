"""Testes do cerebro.py com um LLM falso (sem rede)."""
import json
import unittest

import yaml

from cerebro import NAO_ENTENDI, SEM_RESPOSTA, Cerebro


def cfg(**extra):
    with open("config/agente.yaml", encoding="utf-8") as f:
        c = yaml.safe_load(f)
    return c | extra


class LLMFalso:
    """Devolve as respostas em ordem; uma Exception na lista é levantada (429, 503, timeout)."""

    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.chamadas = []

    def gerar(self, modelo, sistema, mensagens, esquema, timeout_s, temperatura=0.5):
        self.chamadas.append({"modelo": modelo, "mensagens": mensagens, "esquema": esquema})
        r = self.respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r if isinstance(r, str) else json.dumps(r)


class TestCerebro(unittest.TestCase):
    def test_acoes_fora_da_lista_somem(self):
        llm = LLMFalso({"fala": "Au au!", "acoes": ["frente", "sentar", "Damp", "girar_esq", "cumprimentar"]})
        r = Cerebro(cfg(), llm).responder("anda e senta")
        self.assertEqual(r.acoes, ["sentar", "cumprimentar"])

    def test_no_maximo_tres_acoes(self):
        llm = LLMFalso({"fala": "Lá vou eu!", "acoes": ["sentar", "levantar", "sentar", "levantar"]})
        self.assertEqual(Cerebro(cfg(), llm).responder("x").acoes, ["sentar", "levantar", "sentar"])

    def test_esquema_so_tem_a_lista_fechada(self):
        c = Cerebro(cfg(), LLMFalso())
        itens = c.esquema()["properties"]["acoes"]["items"]
        self.assertEqual(itens["enum"], ["sentar", "levantar", "cumprimentar", "parar"])
        self.assertNotIn("", itens["enum"])              # o Gemini recusa enum vazio

    def test_json_quebrado_vira_nao_entendi_sem_acao(self):
        for bruto in ("isso não é json", "[1, 2]", json.dumps({"fala": 3, "acoes": "sentar"})):
            r = Cerebro(cfg(), LLMFalso(bruto)).responder("senta")
            self.assertEqual((r.fala, r.acoes), (NAO_ENTENDI, []), bruto)

    def test_modelo_que_falha_passa_para_o_proximo(self):
        llm = LLMFalso(RuntimeError("503 high demand"), {"fala": "Sentadinho!", "acoes": ["sentar"]})
        r = Cerebro(cfg(), llm).responder("senta")
        self.assertEqual(r.acoes, ["sentar"])
        self.assertEqual(r.modelo, cfg()["modelos"][1])
        self.assertEqual(len(r.erros), 1)

    def test_todos_falham_sem_acao(self):
        llm = LLMFalso(*[TimeoutError()] * len(cfg()["modelos"]))
        r = Cerebro(cfg(), llm).responder("senta")
        self.assertEqual((r.fala, r.acoes), (SEM_RESPOSTA, []))

    def test_fala_limpa_e_curta(self):
        llm = LLMFalso({"fala": "**Au au!** Sou o Caramelo. Adoro o CEIA. E mais uma frase.", "acoes": []})
        self.assertEqual(Cerebro(cfg(), llm).responder("oi").fala, "Au au! Sou o Caramelo.")

    def test_historico_so_com_o_que_foi_lembrado(self):
        llm = LLMFalso({"fala": "Oi!", "acoes": []}, {"fala": "Sentei!", "acoes": ["sentar"]})
        c = Cerebro(cfg(), llm)
        r = c.responder("oi")
        c.lembrar("oi", r)
        c.responder("senta")
        segunda = llm.chamadas[1]["mensagens"]
        self.assertEqual(len(segunda), 3)                # oi, resposta, pedido novo
        self.assertEqual(json.loads(segunda[1][1]), {"fala": "Oi!", "acoes": []})

    def test_historico_limitado(self):
        c = Cerebro(cfg(historico_turnos=2), LLMFalso())
        for i in range(5):
            c.lembrar(f"p{i}", c.interpretar(json.dumps({"fala": "ok", "acoes": []})))
        self.assertEqual(len(c._historico), 4)


if __name__ == "__main__":
    unittest.main()


class TestProvedores(unittest.TestCase):
    def test_esquema_do_claude(self):
        from cerebro import esquema_json
        e = esquema_json(Cerebro(cfg(), LLMFalso()).esquema())
        self.assertEqual(e["type"], "object")
        self.assertFalse(e["additionalProperties"])
        self.assertEqual(e["properties"]["acoes"]["items"]["enum"], ["sentar", "levantar", "cumprimentar", "parar"])
        self.assertNotIn("maxItems", e["properties"]["acoes"])

    def test_roteador_sem_chave_falha_e_o_cerebro_passa_adiante(self):
        from cerebro import Roteador
        c = Cerebro(cfg(modelos=["claude-haiku-5-5", "gemini-x"]),
                    Roteador({"gemini": LLMFalso({"fala": "Sentei!", "acoes": ["sentar"]})}))
        r = c.responder("senta")
        self.assertEqual((r.modelo, r.acoes), ("gemini-x", ["sentar"]))
        self.assertIn("sem chave", r.erros[0])
