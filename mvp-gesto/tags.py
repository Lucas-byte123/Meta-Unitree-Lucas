"""AprilTag e câmera: detectar a tag, calcular a pose dela e transformar pixel em reta.

Usa o módulo aruco do OpenCV, que já vem no ambiente do mvp-gesto e também existe no
OpenCV para Android (docs/apontar.md, experimento E8 compara com o pupil-apriltags).
"""
import datetime
import json
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

DICIONARIO_TAGS = cv2.aruco.DICT_APRILTAG_36h11
ID_TAG_ROBO = 0

# Tabuleiros de calibração (ChArUco), um por papel: (colunas, linhas). gerar_impressao.py imprime;
# calibrar.py precisa saber qual foi impresso (--tabuleiro). Quadrado de 4 cm nos dois: a 360x640,
# quadrado menor fica pequeno demais na imagem. Vale o tamanho medido no papel (--quadrado-mm).
TABULEIROS = {"A4": (6, 4), "A3": (9, 6)}
TABULEIRO_QUADRADO_M = 0.040
TABULEIRO_MARCADOR_PROPORCAO = 0.75  # marcador ocupa 75 % do quadrado
DICIONARIO_TABULEIRO = cv2.aruco.DICT_4X4_50


def cantos_da_tag(lado_m):
    """Cantos do quadrado preto no referencial da tag, na ordem que o detector devolve
    (topo-esquerda, topo-direita, baixo-direita, baixo-esquerda) e que o
    SOLVEPNP_IPPE_SQUARE exige."""
    m = lado_m / 2
    return np.array([[-m, m, 0], [m, m, 0], [m, -m, 0], [-m, -m, 0]], dtype=np.float64)


@dataclass
class Camera:
    """Parâmetros de uma câmera numa resolução: matriz K e distorção do OpenCV."""
    K: np.ndarray
    dist: np.ndarray = field(default_factory=lambda: np.zeros(5))
    largura: int = 0
    altura: int = 0

    @classmethod
    def carregar(cls, caminho):
        d = json.loads(Path(caminho).read_text())
        return cls(np.array(d["K"], float), np.array(d["dist"], float), d["largura"], d["altura"])

    def salvar(self, caminho, **extra):
        d = {"largura": self.largura, "altura": self.altura, "K": self.K.tolist(),
             "dist": np.asarray(self.dist).ravel().tolist(),
             "data": datetime.date.today().strftime("%d/%m/%Y"), **extra}
        Path(caminho).write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n")

    def conferir_tamanho(self, largura, altura):
        if (largura, altura) != (self.largura, self.altura):
            raise ValueError(f"a calibração é de {self.largura}x{self.altura}, mas o quadro é "
                             f"{largura}x{altura}: calibre de novo nesta resolução")

    def raio(self, u, v):
        """Direção (no referencial da câmera) da reta que passa pelo pixel (u, v), já sem a distorção."""
        p = cv2.undistortPoints(np.array([[[u, v]]], np.float64), self.K, self.dist)
        x, y = p.ravel()
        return np.array([x, y, 1.0])

    def projetar(self, pontos_camera):
        """Pontos no referencial da câmera -> pixels (com a distorção da lente)."""
        pts = np.asarray(pontos_camera, np.float64).reshape(-1, 3)
        pix, _ = cv2.projectPoints(pts, np.zeros(3), np.zeros(3), self.K, self.dist)
        return pix.reshape(-1, 2)


def criar_detector():
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    return cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(DICIONARIO_TAGS), params)


def detectar(detector, imagem):
    """Tags na imagem (BGR ou cinza): {id: cantos 4x2 em pixels}."""
    cinza = imagem if imagem.ndim == 2 else cv2.cvtColor(imagem, cv2.COLOR_BGR2GRAY)
    cantos, ids, _ = detector.detectMarkers(cinza)
    if ids is None:
        return {}
    return {int(i): c.reshape(4, 2).astype(np.float64) for i, c in zip(ids.ravel(), cantos)}


@dataclass
class Pose:
    R: np.ndarray      # X_câmera = R @ X_tag + t
    t: np.ndarray
    rvec: np.ndarray   # o mesmo R, no formato do OpenCV (para drawFrameAxes)
    erro_px: float     # erro médio de reprojeção dos 4 cantos


def pose_da_tag(cantos, lado_m, camera):
    """Pose da tag a partir dos 4 cantos detectados e do lado do quadrado preto (medido no papel)."""
    objeto = cantos_da_tag(lado_m)
    ok, rvec, tvec = cv2.solvePnP(objeto, np.asarray(cantos, np.float64), camera.K, camera.dist,
                                  flags=cv2.SOLVEPNP_IPPE_SQUARE)
    if not ok:
        return None
    reproj, _ = cv2.projectPoints(objeto, rvec, tvec, camera.K, camera.dist)
    erro = float(np.mean(np.linalg.norm(reproj.reshape(4, 2) - cantos, axis=1)))
    R, _ = cv2.Rodrigues(rvec)
    return Pose(R, tvec.ravel(), rvec.ravel(), erro)


def criar_tabuleiro(papel="A4", quadrado_m=TABULEIRO_QUADRADO_M):
    return cv2.aruco.CharucoBoard(
        TABULEIROS[papel], quadrado_m, quadrado_m * TABULEIRO_MARCADOR_PROPORCAO,
        cv2.aruco.getPredefinedDictionary(DICIONARIO_TABULEIRO))
