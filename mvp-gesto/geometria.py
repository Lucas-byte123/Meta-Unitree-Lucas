"""Contas do apontar: da pose da tag e de uma reta saindo da câmera até o alvo no chão.

Só numpy, sem OpenCV: o mesmo código deve ser portado para o app (docs/apontar.md).

Referenciais, todos em metros:
- câmera (o do OpenCV): x para a direita na imagem, y para baixo, z para a frente;
- tag: origem no centro da tag; x para a direita e y para cima na imagem impressa;
  z saindo da face impressa. É o do cv2.solvePnP com SOLVEPNP_IPPE_SQUARE e os
  cantos na ordem do detector (tags.CANTOS_DA_TAG);
- robô: origem no chão, embaixo do centro do robô; x para a frente, y para a
  esquerda, z para cima.

A pose da tag vem como (R, t): um ponto X no referencial da tag fica em R @ X + t
no referencial da câmera.
"""
import math
from dataclasses import dataclass

import numpy as np

ALCANCE_MAX_M = 10.0  # alvo mais longe que isso é reta quase paralela ao chão: descartado


@dataclass(frozen=True)
class Montagem:
    """Como a tag está presa no robô (medir uma vez com trena).

    Deitada nas costas, face impressa para cima, topo da imagem impressa apontando
    para a cabeça do robô. `altura`: do chão até a tag, com o robô em pé. `dx`, `dy`:
    onde fica o centro da tag em relação ao centro do robô (x para a frente, y para a
    esquerda). `giro_graus`: quanto a tag foi girada em relação a isso, no sentido
    anti-horário visto de cima.
    """
    altura: float
    dx: float = 0.0
    dy: float = 0.0
    giro_graus: float = 0.0


def raio_pelo_pixel(K, u, v):
    """Direção da reta que sai da câmera e passa pelo pixel (u, v), sem distorção de lente."""
    return np.linalg.solve(np.asarray(K, float), np.array([u, v, 1.0]))


def chao_na_camera(R, t, altura):
    """Plano do chão no referencial da câmera, como (normal para cima, ponto do plano).

    A tag está deitada e paralela ao chão, então o chão é o plano z = -altura da tag.
    """
    R = np.asarray(R, float)
    normal = R @ np.array([0.0, 0.0, 1.0])
    ponto = R @ np.array([0.0, 0.0, -altura]) + np.asarray(t, float).reshape(3)
    return normal, ponto


def altura_da_camera(R, t, altura):
    """Altura da câmera acima do chão. Serve de conferência: com a pessoa em pé, ~1,5 a 1,7 m."""
    normal, ponto = chao_na_camera(R, t, altura)
    return float(-normal @ ponto)


def cruzar_chao(raio, R, t, altura, alcance_max=ALCANCE_MAX_M):
    """Onde a reta que sai da câmera na direção `raio` cruza o chão, no referencial da tag.

    None se a reta não desce até o chão à frente da câmera (acima do horizonte ou
    paralela), se o alvo passa do alcance, ou se a câmera fica abaixo do chão (pose
    da tag virada: a tag não está deitada de face para cima).
    """
    raio = np.asarray(raio, float).reshape(3)
    R = np.asarray(R, float)
    t = np.asarray(t, float).reshape(3)
    normal, ponto = chao_na_camera(R, t, altura)
    if -normal @ ponto <= 0:
        return None
    descida = normal @ raio
    if descida >= -1e-9:
        return None
    lam = (normal @ ponto) / descida
    if lam <= 0:
        return None
    no_chao = lam * raio
    if np.linalg.norm(no_chao) > alcance_max:
        return None
    return R.T @ (no_chao - t)


def _girar(x, y, graus):
    c, s = math.cos(math.radians(graus)), math.sin(math.radians(graus))
    return c * x - s * y, s * x + c * y


def tag_para_robo(p_tag, montagem):
    """Ponto no referencial da tag -> (x, y, z) no referencial do robô."""
    xt, yt, zt = (float(v) for v in np.asarray(p_tag, float).reshape(3))
    # montagem padrão: topo da tag para a frente do robô, x da tag para a direita dele
    x, y = _girar(yt, -xt, montagem.giro_graus)
    return x + montagem.dx, y + montagem.dy, zt + montagem.altura


def robo_para_tag(p_robo, montagem):
    """Inverso de tag_para_robo."""
    x, y, z = (float(v) for v in p_robo)
    xs, ys = _girar(x - montagem.dx, y - montagem.dy, -montagem.giro_graus)
    return np.array([-ys, xs, z - montagem.altura])


def robo_para_camera(p_robo, R, t, montagem):
    """Ponto no referencial do robô -> referencial da câmera (para desenhar na imagem)."""
    return np.asarray(R, float) @ robo_para_tag(p_robo, montagem) + np.asarray(t, float).reshape(3)


def alvo_no_robo(raio, R, t, montagem, alcance_max=ALCANCE_MAX_M):
    """Alvo no chão, (x, y) no referencial do robô, ou None se a reta não cruza o chão à frente."""
    p = cruzar_chao(raio, R, t, montagem.altura, alcance_max)
    if p is None:
        return None
    x, y, _ = tag_para_robo(p, montagem)
    return x, y


def distancia_ate_tag(t):
    """Distância da câmera até o centro da tag."""
    return float(np.linalg.norm(np.asarray(t, float)))
