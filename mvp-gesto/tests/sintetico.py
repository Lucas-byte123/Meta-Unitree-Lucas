"""Cenas de mentira para os testes do apontar: robô, tag, pessoa de óculos e chão.

Tudo começa no referencial do mundo, que aqui é o do robô (origem no chão embaixo
dele, x para a frente, y para a esquerda, z para cima). Daí sai a pose da tag vista
pela câmera e as imagens renderizadas, que os testes comparam com a resposta certa.
"""
import math

import numpy as np

from geometria import Montagem

K_PADRAO = np.array([[500.0, 0.0, 320.0], [0.0, 500.0, 240.0], [0.0, 0.0, 1.0]])
TAMANHO_PADRAO = (640, 480)


def rot_z(graus):
    c, s = math.cos(math.radians(graus)), math.sin(math.radians(graus))
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def tag_no_mundo(montagem):
    """(R, posição) da tag no mundo: colunas de R são os eixos da tag escritos no mundo."""
    g = rot_z(montagem.giro_graus)
    eixo_x = g @ np.array([0.0, -1.0, 0.0])  # x da tag: para a direita do robô
    eixo_y = g @ np.array([1.0, 0.0, 0.0])   # y da tag: para a frente do robô
    R = np.column_stack([eixo_x, eixo_y, [0.0, 0.0, 1.0]])
    return R, np.array([montagem.dx, montagem.dy, montagem.altura])


def camera_olhando(posicao, para):
    """R da câmera no mundo (colunas: x, y, z da câmera escritos no mundo), olhando para `para`."""
    z = np.asarray(para, float) - np.asarray(posicao, float)
    z /= np.linalg.norm(z)
    x = np.cross(z, [0.0, 0.0, 1.0])  # direita, na horizontal
    x /= np.linalg.norm(x)
    y = np.cross(z, x)                # para baixo na imagem
    return np.column_stack([x, y, z])


class Cena:
    """Uma pessoa de óculos em `camera` olhando para `olhar`, e um robô com a tag em `montagem`."""

    def __init__(self, camera=(-1.5, 0.6, 1.6), olhar=(1.0, 0.0, 0.0),
                 montagem=Montagem(altura=0.35), K=K_PADRAO, tamanho=TAMANHO_PADRAO):
        self.C = np.asarray(camera, float)
        self.Rwc = camera_olhando(self.C, olhar)
        self.montagem = montagem
        self.K = np.asarray(K, float)
        self.tamanho = tamanho
        self.Rwt, self.Tw = tag_no_mundo(montagem)

    def pose_da_tag(self):
        """(R, t) da tag vista pela câmera: X_câmera = R @ X_tag + t."""
        R = self.Rwc.T @ self.Rwt
        t = self.Rwc.T @ (self.Tw - self.C)
        return R, t

    def no_camera(self, p_mundo):
        return self.Rwc.T @ (np.asarray(p_mundo, float) - self.C)

    def pixel(self, p_mundo):
        p = self.K @ self.no_camera(p_mundo)
        return p[0] / p[2], p[1] / p[2]


def renderizar_plano(imagem, padrao, cantos_3d_camera, K):
    """Desenha `padrao` (imagem em tons de cinza) num plano do mundo, na imagem `imagem`.

    `cantos_3d_camera`: os 4 cantos do padrão (topo-esq, topo-dir, baixo-dir, baixo-esq
    da imagem do padrão) no referencial da câmera.
    """
    import cv2

    pts = []
    for p in cantos_3d_camera:
        q = K @ p
        pts.append([q[0] / q[2], q[1] / q[2]])
    h, w = padrao.shape[:2]
    origem = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    H = cv2.getPerspectiveTransform(origem, np.float32(pts))
    altura, largura = imagem.shape[:2]
    desenho = cv2.warpPerspective(padrao, H, (largura, altura), flags=cv2.INTER_LINEAR)
    mascara = cv2.warpPerspective(np.full_like(padrao, 255), H, (largura, altura), flags=cv2.INTER_NEAREST)
    imagem[mascara > 0] = desenho[mascara > 0]
    return imagem


def imagem_com_tag(cena, lado_m, id_tag=0, fundo=110):
    """Quadro cinza com a tag 36h11 (com a borda branca de uma célula) nas costas do robô."""
    import cv2

    dic = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    celula = 20
    marcador = cv2.aruco.generateImageMarker(dic, id_tag, 8 * celula)
    padrao = cv2.copyMakeBorder(marcador, celula, celula, celula, celula, cv2.BORDER_CONSTANT, value=255)
    meio = lado_m / 2 * 10 / 8  # o branco em volta é 1 célula de cada lado: 10 células no total
    cantos_tag = [(-meio, meio, 0.0), (meio, meio, 0.0), (meio, -meio, 0.0), (-meio, -meio, 0.0)]
    R, t = cena.pose_da_tag()
    cantos = [R @ np.array(c) + t for c in cantos_tag]
    largura, altura = cena.tamanho
    imagem = np.full((altura, largura), fundo, np.uint8)
    return renderizar_plano(imagem, padrao, cantos, cena.K)
