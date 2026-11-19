import contextlib
import csv
import io
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

import apontar_quadros as aq
from geometria import Montagem
from tests.sintetico import Cena, imagem_com_tag
from tests.test_tags import camera_ideal

LADO = 0.16


class TestApontador(unittest.TestCase):
    def setUp(self):
        self.cena = Cena(camera=(-1.6, 0.4, 1.6), olhar=(0.8, 0.0, 0.0), montagem=Montagem(altura=0.35))
        self.camera = camera_ideal(self.cena)
        self.imagem = imagem_com_tag(self.cena, LADO)
        self.apontador = aq.Apontador(self.camera, LADO, self.cena.montagem)

    def test_alvo_pela_mira(self):
        r = self.apontador.processar(self.imagem, self.cena.pixel((1.5, -0.3, 0.0)))
        self.assertTrue(r.tag)
        self.assertLess(math.dist(r.alvo, (1.5, -0.3)), 0.10)
        self.assertAlmostEqual(r.altura_camera, 1.6, delta=0.05)

    def test_sem_mira_tem_tag_mas_nao_tem_alvo(self):
        r = self.apontador.processar(self.imagem, None)
        self.assertTrue(r.tag)
        self.assertIsNone(r.alvo)

    def test_sem_tag_nao_tem_alvo(self):
        r = self.apontador.processar(np.full_like(self.imagem, 110), (320, 400))
        self.assertFalse(r.tag)
        self.assertIsNone(r.alvo)

    def test_calibracao_de_outra_resolucao_e_erro(self):
        with self.assertRaises(ValueError):
            self.apontador.processar(cv2.resize(self.imagem, (320, 240)), None)

    def test_desenho_nao_quebra(self):
        r = self.apontador.processar(self.imagem, self.cena.pixel((1.5, -0.3, 0.0)))
        tela = aq.desenhar(self.imagem, r, self.camera, self.cena.montagem, LADO, "Pointing_Up")
        self.assertEqual(tela.shape, (*self.imagem.shape, 3))
        sem_nada = aq.desenhar(np.full_like(self.imagem, 110), aq.Resultado(), self.camera, self.cena.montagem, LADO)
        self.assertEqual(sem_nada.shape, (*self.imagem.shape, 3))


class TestQuadros(unittest.TestCase):
    def test_hora_vem_do_nome_do_app(self):
        self.assertEqual(aq.hora_do_nome("q_123456.png", 0), 123456)
        self.assertEqual(aq.hora_do_nome("foto.png", 67), 67)

    def test_pasta_em_ordem_de_hora(self):
        with tempfile.TemporaryDirectory() as d:
            for nome in ["q_300.png", "q_100.png", "q_200.png", "notas.txt"]:
                if nome.endswith(".png"):
                    cv2.imwrite(str(Path(d) / nome), np.zeros((4, 4, 3), np.uint8))
                else:
                    (Path(d) / nome).write_text("x")
            lidos = [(n, t) for n, _, t in aq.quadros_da_pasta(d)]
        self.assertEqual(lidos, [("q_100.png", 100), ("q_200.png", 200), ("q_300.png", 300)])

    def test_linha_mira_centro_pela_linha_de_comando(self):
        cena = Cena(camera=(-1.6, 0.4, 1.6), olhar=(0.8, 0.0, 0.0), montagem=Montagem(altura=0.35))
        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d) / "quadros"
            pasta.mkdir()
            imagem = cv2.cvtColor(imagem_com_tag(cena, LADO), cv2.COLOR_GRAY2BGR)
            for t in (0, 67, 133):
                cv2.imwrite(str(pasta / f"q_{t}.png"), imagem)
            camera_ideal(cena).salvar(Path(d) / "camera.json")
            saida = Path(d) / "alvos.csv"
            argv = ["apontar_quadros.py", "--quadros", str(pasta), "--camera", str(Path(d) / "camera.json"),
                    "--altura", "0.35", "--mira", "centro", "--sem-janela", "--csv", str(saida)]
            texto = io.StringIO()
            with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(texto):
                aq.main()
            with saida.open() as arq:
                linhas = list(csv.DictReader(arq))
        self.assertEqual(len(linhas), 3)
        self.assertTrue(all(l["tag"] == "1" and l["alvo_x"] for l in linhas))
        # o centro da imagem cai no ponto do chão para onde a câmera olha: (0,8; 0)
        self.assertAlmostEqual(float(linhas[0]["alvo_x"]), 0.8, delta=0.05)
        self.assertAlmostEqual(float(linhas[0]["alvo_y"]), 0.0, delta=0.05)
        self.assertIn("com alvo: 3 (100%)", texto.getvalue())


if __name__ == "__main__":
    unittest.main()
