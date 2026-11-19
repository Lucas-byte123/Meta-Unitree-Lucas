import math
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

import calibrar
import geometria
import tags
from geometria import Montagem
from tests.sintetico import Cena, imagem_com_tag, renderizar_plano, rot_z


def camera_ideal(cena):
    largura, altura = cena.tamanho
    return tags.Camera(cena.K.copy(), np.zeros(5), largura, altura)


def angulo_entre(R1, R2):
    c = (np.trace(R1.T @ R2) - 1) / 2
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


class TestTag(unittest.TestCase):
    def setUp(self):
        # pessoa a ~1,8 m do robô, tag de 16 cm: perto do que o E2 vai testar
        self.cena = Cena(camera=(-1.6, 0.4, 1.6), olhar=(0.8, 0.0, 0.0), montagem=Montagem(altura=0.35))
        self.lado = 0.16
        self.camera = camera_ideal(self.cena)
        self.imagem = imagem_com_tag(self.cena, self.lado)

    def test_detecta_a_tag_do_robo(self):
        achadas = tags.detectar(tags.criar_detector(), self.imagem)
        self.assertEqual(list(achadas), [tags.ID_TAG_ROBO])

    def test_pose_bate_com_a_cena(self):
        cantos = tags.detectar(tags.criar_detector(), self.imagem)[tags.ID_TAG_ROBO]
        pose = tags.pose_da_tag(cantos, self.lado, self.camera)
        R, t = self.cena.pose_da_tag()
        self.assertLess(abs(np.linalg.norm(pose.t) - np.linalg.norm(t)) / np.linalg.norm(t), 0.03)
        self.assertLess(angulo_entre(pose.R, R), 3.0)
        self.assertLess(pose.erro_px, 0.5)

    def test_alvo_pela_imagem(self):
        # o caminho todo: imagem -> tag -> pose -> pixel do alvo -> ponto no chão
        cantos = tags.detectar(tags.criar_detector(), self.imagem)[tags.ID_TAG_ROBO]
        pose = tags.pose_da_tag(cantos, self.lado, self.camera)
        for alvo in [(1.0, 0.0), (2.0, -0.5), (0.8, 0.7)]:
            u, v = self.cena.pixel((*alvo, 0.0))
            x, y = geometria.alvo_no_robo(self.camera.raio(u, v), pose.R, pose.t, self.cena.montagem)
            self.assertLess(math.dist((x, y), alvo), 0.10, f"alvo {alvo} saiu em {(x, y)}")

    def test_sem_tag_nao_acha_nada(self):
        self.assertEqual(tags.detectar(tags.criar_detector(), np.full((480, 640), 110, np.uint8)), {})


class TestCamera(unittest.TestCase):
    def test_raio_sem_distorcao_e_a_inversa_de_K(self):
        K = np.array([[400.0, 0, 180], [0, 410.0, 320], [0, 0, 1]])
        cam = tags.Camera(K, np.zeros(5), 360, 640)
        np.testing.assert_allclose(cam.raio(250, 100), np.linalg.solve(K, [250, 100, 1]), atol=1e-9)

    def test_raio_e_projecao_com_distorcao_vao_e_voltam(self):
        K = np.array([[400.0, 0, 180], [0, 400.0, 320], [0, 0, 1]])
        cam = tags.Camera(K, np.array([-0.25, 0.08, 0.001, -0.002, 0.0]), 360, 640)
        for u, v in [(180, 320), (40, 600), (330, 30)]:
            np.testing.assert_allclose(cam.projetar(cam.raio(u, v) * 2.0)[0], (u, v), atol=0.05)

    def test_salvar_e_carregar(self):
        cam = tags.Camera(np.array([[400.0, 0, 180], [0, 401.0, 320], [0, 0, 1]]), np.arange(5) / 100, 360, 640)
        with tempfile.TemporaryDirectory() as d:
            caminho = Path(d) / "camera.json"
            cam.salvar(caminho, erro_rms_px=0.3)
            lida = tags.Camera.carregar(caminho)
        np.testing.assert_allclose(lida.K, cam.K)
        np.testing.assert_allclose(lida.dist, cam.dist)
        self.assertEqual((lida.largura, lida.altura), (360, 640))
        with self.assertRaises(ValueError):
            lida.conferir_tamanho(720, 1280)


def foto_do_tabuleiro(K, tamanho, rx, ry, rz, distancia, desvio=(0.0, 0.0), quadrado_px=60, papel="A3"):
    """Renderiza um tabuleiro ChArUco do projeto numa pose conhecida."""
    tabuleiro = tags.criar_tabuleiro(papel)
    colunas, linhas = tags.TABULEIROS[papel]
    padrao = tabuleiro.generateImage((colunas * quadrado_px, linhas * quadrado_px), marginSize=0, borderBits=1)
    L, A = colunas * tags.TABULEIRO_QUADRADO_M, linhas * tags.TABULEIRO_QUADRADO_M
    # no ChArUco, x do tabuleiro = direita da imagem impressa e y = para baixo (conferido no OpenCV 5.1)
    cantos = np.array([[0, 0, 0], [L, 0, 0], [L, A, 0], [0, A, 0]], float) - [L / 2, A / 2, 0]
    R, _ = cv2.Rodrigues(np.radians([rx, ry, 0.0]))
    R = R @ rot_z(rz)
    centro = np.array([desvio[0], desvio[1], distancia])
    largura, altura = tamanho
    imagem = np.full((altura, largura), 200, np.uint8)
    return renderizar_plano(imagem, padrao, [R @ c + centro for c in cantos], K)


class TestCalibracao(unittest.TestCase):
    def test_recupera_a_camera(self):
        K = np.array([[900.0, 0, 640], [0, 900.0, 360], [0, 0, 1]])
        poses = [(0, 0, 0, 0.8), (25, 0, 5, 0.8), (-25, 0, -5, 0.9), (0, 25, 10, 0.8), (0, -25, -10, 0.85),
                 (20, 20, 0, 0.9), (-20, -20, 15, 0.9), (15, -20, -15, 0.75), (-15, 20, 0, 0.75),
                 (30, 10, 0, 1.0), (-10, 30, 5, 1.0), (10, -30, 0, 0.95)]
        for papel, perto in (("A3", 1.0), ("A4", 0.7)):  # o A4 é menor: fotos mais de perto
            with self.subTest(papel=papel):
                imagens = [foto_do_tabuleiro(K, (1280, 720), rx, ry, rz, d * perto, papel=papel)
                           for rx, ry, rz, d in poses]
                camera, rms, usadas = calibrar.calibrar(imagens, papel=papel)
                self.assertGreaterEqual(usadas, 10)
                self.assertLess(rms, 0.5)
                self.assertLess(abs(camera.K[0, 0] - 900) / 900, 0.02)
                self.assertLess(abs(camera.K[1, 1] - 900) / 900, 0.02)
                self.assertLess(abs(camera.K[0, 2] - 640), 10)
                self.assertLess(abs(camera.K[1, 2] - 360), 10)

    def test_tabuleiro_errado_avisa(self):
        K = np.array([[900.0, 0, 640], [0, 900.0, 360], [0, 0, 1]])
        imagens = [foto_do_tabuleiro(K, (1280, 720), 0, 0, 0, 0.6, papel="A4")] * 6
        with self.assertRaisesRegex(ValueError, "--tabuleiro"):
            calibrar.calibrar(imagens, papel="A3")

    def test_poucas_fotos_nao_calibra(self):
        K = np.array([[900.0, 0, 640], [0, 900.0, 360], [0, 0, 1]])
        with self.assertRaises(ValueError):
            calibrar.calibrar([foto_do_tabuleiro(K, (1280, 720), 0, 0, 0, 0.8)] * 2
                              + [np.full((720, 1280), 200, np.uint8)] * 5)

    def test_fotos_de_tamanhos_diferentes_nao_calibra(self):
        with self.assertRaises(ValueError):
            calibrar.calibrar([np.zeros((640, 360), np.uint8), np.zeros((1280, 720), np.uint8)])


if __name__ == "__main__":
    unittest.main()
