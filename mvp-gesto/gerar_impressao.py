"""Gera as AprilTags e o tabuleiro de calibração para imprimir (docs/apontar.md).

Uso (dentro de mvp-gesto/, com o ambiente virtual ativo):
    python gerar_impressao.py                  # o conjunto padrão, em impressao/
    python gerar_impressao.py --tag 0 18       # só a tag id 0 com quadrado preto de 18 cm

Sai um PDF por tamanho de papel, com cada página já no tamanho da folha a 300 dpi:
- impressao_A4.pdf: tabuleiro de calibração 6x4 (página 1), tag id 0 de 10, 13 e 16 cm
  (páginas 2 a 4) e as tags id 1 a 3, de reserva (páginas 5 a 7). Basta para tudo;
- impressao_A3.pdf: tabuleiro 9x6 e tag id 0 de 20 cm, para quem tiver A3. Uma tag de
  20 cm não cabe em A4 com a borda branca de que ela precisa.

Imprimir em "tamanho real" (100 %), nunca "ajustar à página", e conferir a régua de
10 cm de cada página. Depois, medir com régua o quadrado preto da tag e o quadrado do
tabuleiro: são essas medidas que vão no código (--tag-cm no apontar_quadros.py e
--quadrado-mm no calibrar.py, com --tabuleiro A4 ou A3).
"""
import argparse
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

import tags

DPI = 300
PAPEIS = {"A4": (210, 297), "A3": (297, 420)}   # mm, em pé
MARGEM_MM = 12                                   # área que a impressora pode não imprimir, com folga
# (id, lado do quadrado preto em cm). A id 0 vai no robô; as outras são reserva (alvos fixos no chão).
PADRAO = [(0, 10), (0, 13), (0, 16), (0, 20), (1, 16), (2, 16), (3, 16)]


def px(mm):
    return int(round(mm / 25.4 * DPI))


def mm(pixels):
    return pixels / DPI * 25.4


def pagina_branca(papel, deitada=False):
    largura, altura = PAPEIS[papel]
    if deitada:
        largura, altura = altura, largura
    return np.full((px(altura), px(largura)), 255, np.uint8)


def texto(pagina, linha, x, y, escala=1.6, grossura=3):
    # sem acentos: o putText do OpenCV não desenha caracteres fora do ASCII
    cv2.putText(pagina, linha, (x, y), cv2.FONT_HERSHEY_SIMPLEX, escala, 0, grossura, cv2.LINE_AA)


def regua_10cm(pagina, x, y):
    """Régua de 10 cm, para conferir a escala depois de imprimir."""
    dez = px(100)
    cv2.line(pagina, (x, y), (x + dez, y), 0, 4)
    for cm_ in range(11):
        xi = x + px(10 * cm_)
        cv2.line(pagina, (xi, y), (xi, y - (60 if cm_ in (0, 5, 10) else 30)), 0, 4)
    texto(pagina, "10 cm: confira com uma regua", x, y + 55, 1.2, 2)


def papel_para_tag(lado_cm):
    """Menor papel em que o quadrado preto cabe na área impressa e sobra 1 célula de branco em volta."""
    lado_mm = lado_cm * 10
    for papel, (largura, _) in PAPEIS.items():
        if lado_mm <= largura - 2 * MARGEM_MM and lado_mm * 10 / 8 <= largura:
            return papel
    raise ValueError(f"tag de {lado_cm} cm não cabe num A3")


def pagina_da_tag(id_tag, lado_cm):
    """Página com a tag centrada no alto, legenda e régua. Devolve (papel, imagem, lado real em mm)."""
    papel = papel_para_tag(lado_cm)
    pagina = pagina_branca(papel)
    altura, largura = pagina.shape
    celula = px(lado_cm * 10 / 8)
    lado = 8 * celula  # múltiplo de 8: cada célula com o mesmo número de pixels
    dic = cv2.aruco.getPredefinedDictionary(tags.DICIONARIO_TAGS)
    marcador = cv2.aruco.generateImageMarker(dic, id_tag, lado)
    x0 = (largura - lado) // 2
    y0 = max(px(MARGEM_MM), celula)
    pagina[y0:y0 + lado, x0:x0 + lado] = marcador
    lado_mm = mm(lado)
    y = y0 + lado + celula + 60  # a legenda fica fora da borda branca de 1 célula
    texto(pagina, f"AprilTag 36h11  id {id_tag}", px(MARGEM_MM), y, 2.0, 4)
    texto(pagina, f"quadrado preto: {lado_mm / 10:.2f} cm se impresso em 100%. MECA COM REGUA.", px(MARGEM_MM), y + 80)
    texto(pagina, "Papel fosco, colado numa placa plana e rigida. Nao corte a borda branca.", px(MARGEM_MM), y + 140)
    regua_10cm(pagina, px(MARGEM_MM), y + 280)
    return papel, pagina, lado_mm


def pagina_do_tabuleiro(papel="A4"):
    """Tabuleiro ChArUco do papel pedido, com a folha deitada. Devolve (papel, imagem, quadrado real em mm)."""
    pagina = pagina_branca(papel, deitada=True)
    altura, largura = pagina.shape
    colunas, linhas = tags.TABULEIROS[papel]
    quadrado = px(tags.TABULEIRO_QUADRADO_M * 1000)
    w, h = colunas * quadrado, linhas * quadrado
    imagem = tags.criar_tabuleiro(papel).generateImage((w, h), marginSize=0, borderBits=1)
    x0, y0 = (largura - w) // 2, px(MARGEM_MM)
    pagina[y0:y0 + h, x0:x0 + w] = imagem
    quadrado_mm = mm(quadrado)
    y = y0 + h + 70
    texto(pagina, f"ChArUco {colunas}x{linhas} ({papel}), DICT_4X4_50: quadrado de {quadrado_mm:.2f} mm "
                  f"em 100%. MECA e use --quadrado-mm.", x0, y, 1.3)
    texto(pagina, f"No calibrar.py: --tabuleiro {papel}. Colado numa placa plana e rigida.", x0, y + 55, 1.3)
    regua_10cm(pagina, x0, y + 160)
    if y + 160 + 70 > altura - px(MARGEM_MM) // 2:
        raise ValueError(f"o tabuleiro {papel} não cabe na folha")
    return papel, pagina, quadrado_mm


def salvar_pdfs(paginas, pasta):
    """Um PDF por papel. A 300 dpi, cada página sai do tamanho exato da folha."""
    pasta.mkdir(parents=True, exist_ok=True)
    salvos = []
    for papel in PAPEIS:
        do_papel = [Image.fromarray(p) for pp, p in paginas if pp == papel]
        if not do_papel:
            continue
        caminho = pasta / f"impressao_{papel}.pdf"
        do_papel[0].save(caminho, save_all=True, append_images=do_papel[1:], resolution=DPI)
        salvos.append(caminho)
    return salvos


def main():
    ap = argparse.ArgumentParser(description="Gera tags e tabuleiro de calibração para imprimir")
    ap.add_argument("--tag", nargs=2, type=float, action="append", metavar=("ID", "CM"),
                    help="só esta tag (pode repetir); sem --tag, sai o conjunto padrão e o tabuleiro")
    ap.add_argument("--pasta", default="impressao")
    a = ap.parse_args()

    pedidas = [(int(i), cm_) for i, cm_ in a.tag] if a.tag else PADRAO
    paginas = []
    if not a.tag:  # o tabuleiro vem primeiro em cada PDF: é o primeiro a ser usado
        for papel in tags.TABULEIROS:
            papel, pagina, quadrado_mm = pagina_do_tabuleiro(papel)
            paginas.append((papel, pagina))
            colunas, linhas = tags.TABULEIROS[papel]
            print(f"tabuleiro ChArUco {colunas}x{linhas}: quadrado de {quadrado_mm:.2f} mm ({papel} deitado)")
    for id_tag, lado_cm in pedidas:
        papel, pagina, lado_mm = pagina_da_tag(id_tag, lado_cm)
        paginas.append((papel, pagina))
        print(f"tag id {id_tag}: quadrado preto de {lado_mm / 10:.2f} cm ({papel})")
    for caminho in salvar_pdfs(paginas, Path(a.pasta)):
        print("salvo:", caminho)
    print("Imprima em tamanho real (100 %) e confira a régua de 10 cm de cada página.")


if __name__ == "__main__":
    main()
