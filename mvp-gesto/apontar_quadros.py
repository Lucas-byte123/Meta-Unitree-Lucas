"""Protótipo do apontar no PC: tag do robô + ponta do dedo -> alvo no chão (docs/apontar.md).

Roda em quadros salvos pelo app (botões Foto e Gravar), num vídeo ou na webcam. Para
cada quadro: acha a tag, calcula a pose, pega a ponta do indicador pelo MediaPipe (ou
o centro da imagem) e calcula o ponto do chão, no referencial do robô. Desenha tudo
e grava um CSV para os experimentos E4 a E6.

Uso (dentro de mvp-gesto/, com o ambiente virtual ativo):
    python apontar_quadros.py --camera camera_360x640.json --quadros quadros/sessao/ --altura 0.33
    python apontar_quadros.py --camera camera_webcam.json --webcam 0 --altura 0.33 --mira centro
    python apontar_quadros.py ... --tag-cm 15.9 --csv alvos.csv --anotar anotados/

--altura: do chão até a tag, medida com trena (na caixa ou no robô em pé).
--tag-cm: o quadrado preto medido com régua depois de impresso.
Teclas na janela: q ou Esc sai; espaço pausa.
"""
import argparse
import csv
import re
import statistics
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

import geometria
import tags
from geometria import Montagem

AQUI = Path(__file__).resolve().parent
PONTA_DO_INDICADOR = 8  # dos 21 pontos da mão do MediaPipe
INTERVALO_PADRAO_MS = 67  # ~15 fps, quando o nome do arquivo não diz a hora
EXTENSOES = {".png", ".jpg", ".jpeg"}
VERDE, AMARELO, VERMELHO, BRANCO, PRETO, AZUL = (80, 200, 80), (0, 200, 255), (60, 60, 230), (255, 255, 255), (0, 0, 0), (255, 160, 60)


@dataclass
class Resultado:
    tag: bool = False
    pose: tags.Pose = None
    distancia: float = None       # câmera -> tag, m
    altura_camera: float = None   # conferência: com a pessoa em pé, ~1,5 a 1,7 m
    mira: tuple = None            # pixel usado para mirar
    alvo: tuple = None            # (x, y) no chão, no referencial do robô


class Apontador:
    def __init__(self, camera, lado_m, montagem, id_tag=tags.ID_TAG_ROBO):
        self.camera = camera
        self.lado_m = lado_m
        self.montagem = montagem
        self.id_tag = id_tag
        self.detector = tags.criar_detector()

    def processar(self, imagem, mira):
        """`mira`: pixel (u, v) da ponta do dedo ou do centro da imagem; None se não há mira."""
        altura, largura = imagem.shape[:2]
        self.camera.conferir_tamanho(largura, altura)
        r = Resultado(mira=mira)
        cantos = tags.detectar(self.detector, imagem).get(self.id_tag)
        if cantos is None:
            return r
        pose = tags.pose_da_tag(cantos, self.lado_m, self.camera)
        if pose is None:
            return r
        r.tag, r.pose = True, pose
        r.distancia = geometria.distancia_ate_tag(pose.t)
        r.altura_camera = geometria.altura_da_camera(pose.R, pose.t, self.montagem.altura)
        if mira is not None:
            r.alvo = geometria.alvo_no_robo(self.camera.raio(*mira), pose.R, pose.t, self.montagem)
        return r


def no_chao_para_pixels(pontos_robo, r, camera, montagem):
    """Pontos do chão (referencial do robô) -> pixels, só os que estão à frente da câmera."""
    na_camera = [geometria.robo_para_camera(p, r.pose.R, r.pose.t, montagem) for p in pontos_robo]
    na_frente = [p for p in na_camera if p[2] > 0.05]
    if not na_frente:
        return []
    return [tuple(int(round(c)) for c in px) for px in camera.projetar(na_frente)]


def desenhar(imagem, r, camera, montagem, lado_m, gesto=None):
    tela = imagem.copy() if imagem.ndim == 3 else cv2.cvtColor(imagem, cv2.COLOR_GRAY2BGR)
    if r.tag:
        cv2.drawFrameAxes(tela, camera.K, camera.dist, r.pose.rvec, r.pose.t, lado_m / 2, 2)
        robo = no_chao_para_pixels([(0.0, 0.0, 0.0)], r, camera, montagem)
        if robo:
            cv2.circle(tela, robo[0], 6, AZUL, -1)
            cv2.putText(tela, "robo", (robo[0][0] + 8, robo[0][1]), cv2.FONT_HERSHEY_SIMPLEX, 0.5, AZUL, 1)
        if r.alvo:
            caminho = [(r.alvo[0] * k / 20, r.alvo[1] * k / 20, 0.0) for k in range(21)]
            pts = no_chao_para_pixels(caminho, r, camera, montagem)
            if len(pts) > 1:
                cv2.polylines(tela, [np.array(pts, np.int32)], False, VERDE, 2)
    if r.mira:
        u, v = (int(round(c)) for c in r.mira)
        cor = VERDE if r.alvo else AMARELO
        cv2.drawMarker(tela, (u, v), cor, cv2.MARKER_CROSS, 22, 2)

    # sem acentos: o putText do OpenCV não desenha caracteres fora do ASCII
    if r.tag:
        linha1 = f"tag a {r.distancia:.2f} m | camera a {r.altura_camera:.2f} m do chao | erro {r.pose.erro_px:.1f} px"
    else:
        linha1 = "sem tag"
    if r.alvo:
        linha2 = f"alvo: x {r.alvo[0]:+.2f} y {r.alvo[1]:+.2f} m ({np.hypot(*r.alvo):.2f} m)"
    else:
        linha2 = "sem alvo" + ("" if r.mira else " (sem mira)")
    linhas = [linha1, linha2] + ([f"gesto: {gesto}"] if gesto else [])
    cv2.rectangle(tela, (0, 0), (tela.shape[1], 8 + 20 * len(linhas)), PRETO, -1)
    for i, linha in enumerate(linhas):
        cv2.putText(tela, linha, (6, 20 + 20 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.5, BRANCO, 1)
    return tela


def hora_do_nome(nome, padrao):
    """O app salva q_<t_ms>.png; outros nomes usam o índice do quadro."""
    m = re.search(r"q_(\d+)", nome)
    return int(m.group(1)) if m else padrao


def quadros_da_pasta(pasta):
    arquivos = sorted((p for p in Path(pasta).iterdir() if p.suffix.lower() in EXTENSOES),
                      key=lambda p: (hora_do_nome(p.name, 0), p.name))
    for i, p in enumerate(arquivos):
        imagem = cv2.imread(str(p))
        if imagem is not None:
            yield p.name, imagem, hora_do_nome(p.name, i * INTERVALO_PADRAO_MS)


def quadros_da_captura(cap, de_video):
    t0, i = time.monotonic(), 0
    while True:
        ok, imagem = cap.read()
        if not ok:
            return
        t = int(cap.get(cv2.CAP_PROP_POS_MSEC)) if de_video else int((time.monotonic() - t0) * 1000)
        yield f"quadro_{i:05d}", imagem, t
        i += 1


class Mao:
    """Ponta do indicador e gesto pelo MediaPipe (o mesmo modelo do gesto_webcam.py e do app)."""

    def __init__(self, modelo):
        import mediapipe as mp
        from gesto_webcam import carregar_reconhecedor
        self.mp = mp
        self.rec = carregar_reconhecedor(modelo)
        self.ultimo_t = -1

    def ler(self, imagem, t_ms):
        t = max(t_ms, self.ultimo_t + 1)  # o MediaPipe exige hora sempre crescente
        self.ultimo_t = t
        rgb = cv2.cvtColor(imagem, cv2.COLOR_BGR2RGB)
        r = self.rec.recognize_for_video(self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb), t)
        if not r.hand_landmarks:
            return None, None, 0.0
        h, w = imagem.shape[:2]
        p = r.hand_landmarks[0][PONTA_DO_INDICADOR]
        gesto, conf = None, 0.0
        if r.gestures:
            gesto, conf = r.gestures[0][0].category_name, r.gestures[0][0].score
        return (p.x * w, p.y * h), gesto, conf


def linha_do_csv(nome, t, r, gesto, conf):
    def f(v):
        return "" if v is None else f"{v:.4f}"
    return {
        "quadro": nome, "t_ms": t, "tag": int(r.tag), "distancia_tag_m": f(r.distancia),
        "altura_camera_m": f(r.altura_camera), "erro_px": f(r.pose.erro_px if r.pose else None),
        "gesto": gesto or "", "confianca": f"{conf:.3f}",
        "mira_u": f(r.mira[0] if r.mira else None), "mira_v": f(r.mira[1] if r.mira else None),
        "alvo_x": f(r.alvo[0] if r.alvo else None), "alvo_y": f(r.alvo[1] if r.alvo else None),
    }


COLUNAS = list(linha_do_csv("", 0, Resultado(), None, 0.0))


def resumir(vistos):
    """`vistos`: lista de (Resultado, gesto)."""
    total = len(vistos)
    com_tag = sum(1 for r, _ in vistos if r.tag)
    alvos = [r.alvo for r, _ in vistos if r.alvo]
    print("\n=== Resumo ===")
    print(f"Quadros: {total}; com a tag: {com_tag} ({100 * com_tag / max(total, 1):.0f}%); "
          f"com alvo: {len(alvos)} ({100 * len(alvos) / max(total, 1):.0f}%)")
    if alvos:
        xs, ys = zip(*alvos)
        print(f"Alvo mediano: x {statistics.median(xs):+.3f} y {statistics.median(ys):+.3f} m "
              f"(desvio x {statistics.pstdev(xs):.3f}, y {statistics.pstdev(ys):.3f} m)")
    gestos = {}
    for _, g in vistos:
        if g:
            gestos[g] = gestos.get(g, 0) + 1
    if gestos:
        print("Gestos vistos:", dict(sorted(gestos.items(), key=lambda kv: -kv[1])))


def main():
    ap = argparse.ArgumentParser(description="Tag do robô + ponta do dedo -> alvo no chão")
    fonte = ap.add_mutually_exclusive_group(required=True)
    fonte.add_argument("--quadros", help="pasta com os quadros salvos pelo app")
    fonte.add_argument("--video", help="arquivo de vídeo")
    fonte.add_argument("--webcam", type=int, help="índice da webcam")
    ap.add_argument("--camera", required=True, help="calibração (JSON do calibrar.py) na resolução dos quadros")
    ap.add_argument("--altura", type=float, required=True, help="do chão até a tag, em m (medida com trena)")
    ap.add_argument("--tag-cm", type=float, default=16.0, help="quadrado preto medido no papel, em cm")
    ap.add_argument("--id-tag", type=int, default=tags.ID_TAG_ROBO)
    ap.add_argument("--dx", type=float, default=0.0, help="centro da tag à frente do centro do robô, m")
    ap.add_argument("--dy", type=float, default=0.0, help="centro da tag à esquerda do centro do robô, m")
    ap.add_argument("--giro", type=float, default=0.0, help="giro da tag em graus (anti-horário, visto de cima)")
    ap.add_argument("--mira", choices=["dedo", "centro"], default="dedo")
    ap.add_argument("--modelo", default=str(AQUI / "gesture_recognizer.task"))
    ap.add_argument("--csv", help="CSV com o resultado de cada quadro")
    ap.add_argument("--anotar", help="pasta para salvar os quadros com o desenho")
    ap.add_argument("--sem-janela", action="store_true")
    a = ap.parse_args()

    camera = tags.Camera.carregar(a.camera)
    montagem = Montagem(a.altura, a.dx, a.dy, a.giro)
    apontador = Apontador(camera, a.tag_cm / 100, montagem, a.id_tag)
    mao = Mao(a.modelo) if a.mira == "dedo" else None

    cap = None
    if a.quadros:
        quadros = quadros_da_pasta(a.quadros)
    else:
        cap = cv2.VideoCapture(a.video if a.video else a.webcam)
        if not cap.isOpened():
            sys.exit(f"não abriu {a.video or f'a webcam {a.webcam}'}")
        quadros = quadros_da_captura(cap, bool(a.video))
    if a.anotar:
        Path(a.anotar).mkdir(parents=True, exist_ok=True)

    vistos, linhas = [], []
    pausado = False
    try:
        for nome, imagem, t in quadros:
            gesto, conf = None, 0.0
            if mao:
                mira, gesto, conf = mao.ler(imagem, t)
            else:
                h, w = imagem.shape[:2]
                mira = (w / 2, h / 2)
            try:
                r = apontador.processar(imagem, mira)
            except ValueError as e:
                sys.exit(str(e))
            vistos.append((r, gesto))
            linhas.append(linha_do_csv(nome, t, r, gesto, conf))
            if a.anotar or not a.sem_janela:
                tela = desenhar(imagem, r, camera, montagem, apontador.lado_m, gesto)
                if a.anotar:
                    cv2.imwrite(str(Path(a.anotar) / f"{Path(nome).stem}.png"), tela)
                if not a.sem_janela:
                    cv2.imshow("apontar", tela)
                    tecla = cv2.waitKey(0 if pausado else 1) & 0xFF
                    if tecla in (ord("q"), 27):
                        break
                    if tecla == ord(" "):
                        pausado = not pausado
    finally:
        if cap:
            cap.release()
        cv2.destroyAllWindows()
        resumir(vistos)
        if a.csv:
            with open(a.csv, "w", newline="") as arq:
                escritor = csv.DictWriter(arq, fieldnames=COLUNAS)
                escritor.writeheader()
                escritor.writerows(linhas)
            print("CSV salvo em", a.csv)


if __name__ == "__main__":
    main()
