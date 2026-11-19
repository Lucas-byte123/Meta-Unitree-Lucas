"""Calibra a câmera dos óculos com fotos do tabuleiro ChArUco (docs/apontar.md, E3).

Cada resolução precisa da sua calibração. Tire ~20 fotos do tabuleiro pelo app
("Foto"), de ângulos e distâncias diferentes, com o tabuleiro inteiro ou quase na
imagem, e copie para o PC com adb pull.

Uso (dentro de mvp-gesto/, com o ambiente virtual ativo):
    python calibrar.py quadros/fotos_<...>_360x640/ --quadrado-mm 39.9
    python calibrar.py quadros/fotos_<...>_360x640/ --tabuleiro A3 --saida camera_oculos_360x640.json

--quadrado-mm: o lado do quadrado medido com régua no tabuleiro impresso.
--tabuleiro: qual foi impresso, A4 (6x4, o padrão) ou A3 (9x6).
"""
import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

import tags

MIN_CANTOS = 8       # foto com menos cantos achados não entra
MIN_FOTOS = 5        # menos que isso não calibra
FOTOS_BOAS = 15      # abaixo disso, avisa
EXTENSOES = {".png", ".jpg", ".jpeg"}


def cantos_do_tabuleiro(detector, tabuleiro, imagem):
    """(pontos 3D, pixels) dos cantos achados numa foto, ou None se achou poucos."""
    cinza = imagem if imagem.ndim == 2 else cv2.cvtColor(imagem, cv2.COLOR_BGR2GRAY)
    cantos, ids, _, _ = detector.detectBoard(cinza)
    if ids is None or len(ids) < MIN_CANTOS:
        return None
    objeto, imagem_pts = tabuleiro.matchImagePoints(cantos, ids)
    return objeto, imagem_pts


def calibrar(imagens, quadrado_m=tags.TABULEIRO_QUADRADO_M, papel="A4"):
    """Calibra com uma lista de imagens do mesmo tamanho. Devolve (Camera, erro_rms_px, fotos_usadas)."""
    tabuleiro = tags.criar_tabuleiro(papel, quadrado_m)
    detector = cv2.aruco.CharucoDetector(tabuleiro)
    objetos, pixels, tamanho = [], [], None
    for imagem in imagens:
        h, w = imagem.shape[:2]
        if tamanho is None:
            tamanho = (w, h)
        elif (w, h) != tamanho:
            raise ValueError(f"fotos de tamanhos diferentes: {tamanho} e {(w, h)}; calibre cada resolução à parte")
        achado = cantos_do_tabuleiro(detector, tabuleiro, imagem)
        if achado is not None:
            objetos.append(achado[0])
            pixels.append(achado[1])
    if len(objetos) < MIN_FOTOS:
        raise ValueError(f"o tabuleiro apareceu bem em só {len(objetos)} fotos; precisa de pelo menos {MIN_FOTOS}. "
                         f"Confira também se o --tabuleiro ({papel}) é o que foi impresso")
    rms, K, dist, _, _ = cv2.calibrateCamera(objetos, pixels, tamanho, None, None)
    return tags.Camera(K, dist.ravel(), tamanho[0], tamanho[1]), float(rms), len(objetos)


def main():
    ap = argparse.ArgumentParser(description="Calibra a câmera com fotos do tabuleiro ChArUco")
    ap.add_argument("pasta", help="pasta com as fotos (png ou jpg)")
    ap.add_argument("--quadrado-mm", type=float, default=tags.TABULEIRO_QUADRADO_M * 1000,
                    help="lado do quadrado medido no papel, em mm")
    ap.add_argument("--tabuleiro", choices=list(tags.TABULEIROS), default="A4", help="qual tabuleiro foi impresso")
    ap.add_argument("--saida", help="arquivo JSON (padrão: camera_<largura>x<altura>.json)")
    a = ap.parse_args()

    arquivos = sorted(p for p in Path(a.pasta).iterdir() if p.suffix.lower() in EXTENSOES)
    if not arquivos:
        sys.exit(f"nenhuma foto em {a.pasta}")
    imagens = [cv2.imread(str(p)) for p in arquivos]
    try:
        camera, rms, usadas = calibrar(imagens, a.quadrado_mm / 1000, a.tabuleiro)
    except ValueError as e:
        sys.exit(f"não deu para calibrar: {e}")

    saida = a.saida or f"camera_{camera.largura}x{camera.altura}.json"
    camera.salvar(saida, erro_rms_px=round(rms, 4), fotos=usadas, tabuleiro=a.tabuleiro, quadrado_mm=a.quadrado_mm)
    fx, fy, cx, cy = camera.K[0, 0], camera.K[1, 1], camera.K[0, 2], camera.K[1, 2]
    campo_h = 2 * np.degrees(np.arctan(camera.largura / (2 * fx)))
    print(f"Fotos: {len(arquivos)}, com o tabuleiro: {usadas}")
    print(f"Resolução: {camera.largura}x{camera.altura}")
    print(f"fx={fx:.1f} fy={fy:.1f} cx={cx:.1f} cy={cy:.1f} (campo horizontal ~{campo_h:.0f} graus)")
    print(f"Distorção: {np.round(camera.dist, 4).tolist()}")
    print(f"Erro de reprojeção: {rms:.3f} px (regra prática: abaixo de 0,5 px está bom)")
    if usadas < FOTOS_BOAS:
        print(f"Atenção: só {usadas} fotos boas; com {FOTOS_BOAS} ou mais o resultado fica mais firme.")
    print(f"Salvo em {saida}")


if __name__ == "__main__":
    main()
