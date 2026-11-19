import tempfile
import unittest
from pathlib import Path

import cv2

import calibrar
import gerar_impressao as gi
import tags


class TestImpressao(unittest.TestCase):
    def test_tag_tem_o_tamanho_pedido_e_e_detectada(self):
        papel, pagina, lado_mm = gi.pagina_da_tag(2, 16)
        self.assertEqual(papel, "A4")
        self.assertEqual(pagina.shape, (gi.px(297), gi.px(210)))
        self.assertLess(abs(lado_mm - 160), 0.5)
        pequena = cv2.resize(pagina, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
        achadas = tags.detectar(tags.criar_detector(), pequena)
        self.assertEqual(list(achadas), [2])
        lado_px = cv2.norm(achadas[2][0] - achadas[2][1])
        self.assertLess(abs(gi.mm(lado_px * 4) - 160), 1.0)

    def test_tag_grande_vai_para_o_a3(self):
        self.assertEqual(gi.papel_para_tag(10), "A4")
        self.assertEqual(gi.papel_para_tag(20), "A3")
        with self.assertRaises(ValueError):
            gi.papel_para_tag(35)

    def test_tabuleiros_impressos_servem_para_calibrar(self):
        for papel in ("A4", "A3"):
            with self.subTest(papel=papel):
                p, pagina, quadrado_mm = gi.pagina_do_tabuleiro(papel)
                self.assertEqual(p, papel)
                largura, altura = gi.PAPEIS[papel]
                self.assertEqual(pagina.shape, (gi.px(largura), gi.px(altura)))  # deitada
                self.assertLess(abs(quadrado_mm - 40), 0.1)
                pequena = cv2.resize(pagina, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
                tabuleiro = tags.criar_tabuleiro(papel)
                achado = calibrar.cantos_do_tabuleiro(cv2.aruco.CharucoDetector(tabuleiro), tabuleiro, pequena)
                self.assertIsNotNone(achado)
                colunas, linhas = tags.TABULEIROS[papel]
                self.assertEqual(len(achado[0]), (colunas - 1) * (linhas - 1))

    def test_tags_do_padrao_cabem_em_a4_menos_a_de_20(self):
        papeis = {cm_: gi.papel_para_tag(cm_) for _, cm_ in gi.PADRAO}
        self.assertEqual(papeis, {10: "A4", 13: "A4", 16: "A4", 20: "A3"})

    def test_pdf_sai_no_tamanho_da_folha(self):
        with tempfile.TemporaryDirectory() as d:
            paginas = [gi.pagina_da_tag(0, 10)[:2], gi.pagina_da_tag(0, 20)[:2]]
            salvos = gi.salvar_pdfs(paginas, Path(d))
            self.assertEqual([p.name for p in salvos], ["impressao_A4.pdf", "impressao_A3.pdf"])
            texto = salvos[0].read_bytes()
        # MediaBox em pontos (1/72 pol.): A4 = 595 x 842
        self.assertIn(b"/MediaBox [ 0 0 595.2 841.92 ]", texto)


if __name__ == "__main__":
    unittest.main()
