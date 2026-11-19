import math
import unittest

import numpy as np

import geometria
from geometria import Montagem
from tests.sintetico import Cena


class TestMontagem(unittest.TestCase):
    def test_ida_e_volta_entre_tag_e_robo(self):
        m = Montagem(altura=0.35, dx=-0.12, dy=0.03, giro_graus=37)
        for p in [(0.0, 0.0, 0.0), (1.5, -0.7, 0.0), (-2.0, 3.0, 0.2)]:
            de_volta = geometria.tag_para_robo(geometria.robo_para_tag(p, m), m)
            np.testing.assert_allclose(de_volta, p, atol=1e-9)

    def test_montagem_padrao_topo_da_tag_para_a_frente(self):
        m = Montagem(altura=0.35)
        # 1 m "para cima" na imagem da tag = 1 m à frente do robô
        np.testing.assert_allclose(geometria.tag_para_robo((0, 1, 0), m), (1, 0, 0.35), atol=1e-12)
        # x da tag = direita do robô = y negativo
        np.testing.assert_allclose(geometria.tag_para_robo((1, 0, 0), m), (0, -1, 0.35), atol=1e-12)
        # o chão fica em z = -altura no referencial da tag
        self.assertAlmostEqual(geometria.tag_para_robo((0, 0, -0.35), m)[2], 0.0)


class TestAlvoNoChao(unittest.TestCase):
    def alvo(self, cena, ponto):
        R, t = cena.pose_da_tag()
        raio = cena.no_camera(ponto)
        return geometria.alvo_no_robo(raio, R, t, cena.montagem)

    def test_recupera_pontos_no_chao(self):
        cena = Cena()
        for ponto in [(1.0, 0.0, 0.0), (2.5, -0.8, 0.0), (0.5, 1.2, 0.0), (-0.5, 0.3, 0.0)]:
            x, y = self.alvo(cena, ponto)
            self.assertAlmostEqual(x, ponto[0], places=6)
            self.assertAlmostEqual(y, ponto[1], places=6)

    def test_com_tag_deslocada_e_girada(self):
        cena = Cena(montagem=Montagem(altura=0.31, dx=-0.15, dy=0.04, giro_graus=-90))
        x, y = self.alvo(cena, (1.7, 0.4, 0.0))
        self.assertAlmostEqual(x, 1.7, places=6)
        self.assertAlmostEqual(y, 0.4, places=6)

    def test_pelo_pixel(self):
        cena = Cena()
        u, v = cena.pixel((2.0, -0.5, 0.0))
        R, t = cena.pose_da_tag()
        x, y = geometria.alvo_no_robo(geometria.raio_pelo_pixel(cena.K, u, v), R, t, cena.montagem)
        self.assertAlmostEqual(x, 2.0, places=6)
        self.assertAlmostEqual(y, -0.5, places=6)

    def test_reta_acima_do_horizonte_nao_tem_alvo(self):
        cena = Cena()
        R, t = cena.pose_da_tag()
        raio_para_cima = cena.no_camera(cena.C + np.array([1.0, 0.0, 0.5]))
        self.assertIsNone(geometria.alvo_no_robo(raio_para_cima, R, t, cena.montagem))

    def test_alvo_longe_demais_e_descartado(self):
        cena = Cena()
        R, t = cena.pose_da_tag()
        raio = cena.no_camera((30.0, 0.0, 0.0))
        self.assertIsNone(geometria.alvo_no_robo(raio, R, t, cena.montagem))

    def test_tag_virada_nao_tem_alvo(self):
        # tag de cabeça para baixo: a câmera ficaria "abaixo do chão"
        cena = Cena()
        R, t = cena.pose_da_tag()
        virada = R @ np.diag([1.0, -1.0, -1.0])
        self.assertIsNone(geometria.alvo_no_robo(cena.no_camera((1.0, 0.0, 0.0)), virada, t, cena.montagem))

    def test_altura_e_distancia_da_camera(self):
        cena = Cena(camera=(-1.5, 0.6, 1.62))
        R, t = cena.pose_da_tag()
        self.assertAlmostEqual(geometria.altura_da_camera(R, t, cena.montagem.altura), 1.62, places=9)
        esperado = math.dist(cena.C, (0.0, 0.0, cena.montagem.altura))
        self.assertAlmostEqual(geometria.distancia_ate_tag(t), esperado, places=9)

    def test_robo_para_camera_bate_com_a_cena(self):
        cena = Cena(montagem=Montagem(altura=0.3, dx=0.1, giro_graus=20))
        R, t = cena.pose_da_tag()
        p = (1.2, -0.4, 0.0)
        np.testing.assert_allclose(geometria.robo_para_camera(p, R, t, cena.montagem), cena.no_camera(p), atol=1e-9)


if __name__ == "__main__":
    unittest.main()
