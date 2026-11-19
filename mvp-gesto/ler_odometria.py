"""Lê a posição e o giro do Go2 pelo WebRTC, sem mandar nenhum comando (docs/apontar.md, sessão R1).

Assina os dois tópicos de estado da biblioteca (rt/lf/sportmodestate e
rt/sportmodestate) e mostra, a cada 0,5 s, a posição, o giro, quanto o robô andou
desde o começo e quantas mensagens por segundo chegam em cada tópico. Ande com o robô
pelo controle (2 m em linha reta, um giro de 90 graus) e compare com a trena.

Uso (dentro de mvp-gesto/, com requirements-webrtc.txt instalado; app da Unitree fechado):
    python ler_odometria.py --ip 192.168.x.y
    python ler_odometria.py --ip 192.168.x.y --segundos 60 --csv odometria.csv
Ctrl+C para sair.
"""
import argparse
import csv
import math
import os
import sys
import threading
import time

from checar_go2 import DICAS
from ponte import RoboGo2WebRTC, ler_estado

TOPICOS = {"lf": "LF_SPORT_MOD_STATE", "alta": "SPORT_MOD_STATE"}


class Leitor:
    """Guarda o que chega de cada tópico. receber() roda na thread do WebRTC."""

    def __init__(self):
        self._trava = threading.Lock()
        self.inicio = time.monotonic()
        self.contagem = {nome: 0 for nome in TOPICOS}
        self.primeiro = {}
        self.ultimo = {}
        self.linhas = []  # para o CSV

    def receber(self, nome, msg):
        estado = ler_estado(msg)
        if estado is None:
            return
        t = time.monotonic() - self.inicio
        with self._trava:
            self.contagem[nome] += 1
            self.primeiro.setdefault(nome, estado)
            self.ultimo[nome] = estado
            self.linhas.append((round(t, 3), nome, *(round(v, 4) for v in estado)))

    def resumo(self, nome):
        """Texto curto de um tópico: posição, giro, quanto andou e mensagens por segundo."""
        with self._trava:
            if nome not in self.ultimo:
                return f"{nome}: nada ainda"
            x, y, giro = self.ultimo[nome]
            x0, y0, giro0 = self.primeiro[nome]
            taxa = self.contagem[nome] / max(time.monotonic() - self.inicio, 1e-6)
        girou = math.degrees(math.atan2(math.sin(giro - giro0), math.cos(giro - giro0)))
        return (f"{nome}: x {x:+.3f} y {y:+.3f} giro {math.degrees(giro):+6.1f} graus | "
                f"andou {math.hypot(x - x0, y - y0):.3f} m, girou {girou:+.1f} graus | {taxa:.0f} msg/s")


def main():
    ap = argparse.ArgumentParser(description="Lê a posição do Go2 pelo WebRTC, sem mover nada")
    ap.add_argument("--ip", help="IP do Go2 (modo sta)")
    ap.add_argument("--modo", choices=["sta", "ap"], default="sta")
    ap.add_argument("--segundos", type=float, default=0, help="para sozinho depois disso (0 = só com Ctrl+C)")
    ap.add_argument("--csv", help="grava cada mensagem: t_s, topico, x, y, giro_rad")
    a = ap.parse_args()
    if a.modo == "sta" and not a.ip:
        ap.error("no modo sta, passe --ip")

    print("Conectando...")
    try:
        robo = RoboGo2WebRTC(a.ip, os.environ.get("UNITREE_AES_128_KEY"), a.modo)
    except Exception as e:
        print(f"\nNão conectou: {type(e).__name__}: {e}")
        if type(e).__name__ in DICAS:
            print(DICAS[type(e).__name__])
        sys.exit(1)
    leitor = Leitor()
    try:
        for nome, topico in TOPICOS.items():
            robo.assinar(topico, lambda msg, nome=nome: leitor.receber(nome, msg))
        print("Lendo. Ande com o robô pelo controle; Ctrl+C para sair.")
        while not a.segundos or time.monotonic() - leitor.inicio < a.segundos:
            time.sleep(0.5)
            print(" || ".join(leitor.resumo(nome) for nome in TOPICOS))
    except KeyboardInterrupt:
        pass
    finally:
        robo._rodar(robo.conn.disconnect(), robo.PRAZO_S)
        print("\n=== Resumo ===")
        for nome in TOPICOS:
            print(leitor.resumo(nome))
        if a.csv:
            with open(a.csv, "w", newline="") as arq:
                escritor = csv.writer(arq)
                escritor.writerow(["t_s", "topico", "x", "y", "giro_rad"])
                escritor.writerows(leitor.linhas)
            print("CSV salvo em", a.csv)
    print("Pronto. Nenhum comando de movimento foi enviado.")


if __name__ == "__main__":
    main()
