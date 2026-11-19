"""Texto -> voz do Caramelo: Piper local (pt_BR faber medium, a mesma voz do teleop-g1-agent) na
caixa de som padrão do Windows.

Siglas trocadas pela pronúncia só no áudio, como em extras/agent/tts.py do teleop-g1-agent.
A fala não bloqueia: falar() começa a tocar e volta na hora; parar() corta (para, botão de gravar,
frase nova).
"""
import io
import re
import threading
import wave

import numpy as np


def pronunciar(texto: str, trocas: dict) -> str:
    for padrao, falado in trocas.items():
        texto = re.sub(padrao, falado, texto)
    return texto


def achar_saida(nome: str | None):
    """Índice da saída de som cujo nome contém `nome` (ex.: "JBL"); None = saída padrão do Windows.

    Prefere o MME: ele converte a taxa do Piper (22 050 Hz) sozinho; o WASAPI recusaria.
    """
    if not nome:
        return None
    import sounddevice as sd
    candidatos = [(sd.query_hostapis(d["hostapi"])["name"] != "MME", i) for i, d in enumerate(sd.query_devices())
                  if d["max_output_channels"] > 0 and nome.lower() in d["name"].lower()]
    if not candidatos:
        nomes = sorted({d["name"] for d in sd.query_devices() if d["max_output_channels"] > 0})
        raise RuntimeError(f"saída de som com '{nome}' não encontrada. O Windows vê: {'; '.join(nomes)}")
    return min(candidatos)[1]


class Fala:
    def __init__(self, voz_onnx: str, trocas: dict, tocar=None, parar=None, saida: str | None = None):
        from piper import PiperVoice
        self._voz, self._trocas = PiperVoice.load(voz_onnx), trocas
        self._lock = threading.Lock()
        self._geracao = 0
        if tocar is None:                       # os testes passam falsos; aqui, a caixa de som
            import sounddevice as sd
            dispositivo = achar_saida(saida)
            self.nome_saida = sd.query_devices(dispositivo if dispositivo is not None else sd.default.device[1])["name"]
            tocar, parar = (lambda a, t: sd.play(a, t, device=dispositivo)), sd.stop
        self._tocar, self._parar = tocar, parar
        self.sintetizar("Au.")                  # aquece (a 1ª síntese leva ~1 s)

    def sintetizar(self, texto: str):
        """(amostras int16, taxa em Hz)."""
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            self._voz.synthesize_wav(pronunciar(texto, self._trocas), wav)
        with wave.open(io.BytesIO(buffer.getvalue())) as wav:
            return np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16), wav.getframerate()

    def falar(self, texto: str):
        """Sintetiza e começa a tocar. Se parar() vier durante a síntese, não toca."""
        with self._lock:
            self._geracao += 1
            geracao = self._geracao
        amostras, taxa = self.sintetizar(texto)
        with self._lock:
            if geracao == self._geracao:
                self._tocar(amostras, taxa)

    def parar(self):
        with self._lock:
            self._geracao += 1
            self._parar()
