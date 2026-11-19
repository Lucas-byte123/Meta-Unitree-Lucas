"""Microfone -> texto: grava entre dois Enter e transcreve com faster-whisper local.

Copiado do teleop-g1-agent (src/g1_voz/g1_voz/escuta.py): dica de vocabulário, uma passada só
(temperature 0), filtro de silêncio (VAD) com segunda tentativa sem ele, e limiar de volume para o
Whisper não inventar frase em cima do silêncio.
"""
import glob
import io
import math
import os
import site
import threading
import time
import wave

import numpy as np

TAXA_HZ = 16000
LIMIAR_RMS = 100      # abaixo disso é silêncio: sem isso o Whisper alucina ("legendas por...")
VAD = {"threshold": 0.35, "min_speech_duration_ms": 120, "min_silence_duration_ms": 600, "speech_pad_ms": 400}


def preparar_cuda():
    """No Windows o ctranslate2 só acha as DLLs do CUDA (pacotes nvidia-*-cu12) se a pasta estiver no caminho."""
    if os.name != "nt":
        return
    for raiz in site.getsitepackages():
        for pasta in glob.glob(os.path.join(raiz, "nvidia", "*", "bin")):
            os.add_dll_directory(pasta)
            os.environ["PATH"] = pasta + os.pathsep + os.environ["PATH"]


class Gravador:
    """Captura 16 kHz mono int16 pelo PortAudio. O microfone só abre na primeira gravação."""

    def __init__(self, dispositivo=None, maximo_s=15.0):
        self._dispositivo, self._stream = dispositivo, None
        self._partes, self._lock = [], threading.Lock()
        self._maximo_bytes = int(maximo_s * TAXA_HZ) * 2
        self._tamanho = 0
        self.gravando = False

    def _callback(self, dados, frames, tempo, status):
        if not self.gravando:
            return
        with self._lock:
            if self._tamanho < self._maximo_bytes:      # passou do máximo: guarda só o começo
                pedaco = bytes(dados)
                self._partes.append(pedaco)
                self._tamanho += len(pedaco)

    def iniciar(self):
        if self._stream is None:
            import sounddevice as sd
            self._stream = sd.InputStream(samplerate=TAXA_HZ, channels=1, dtype="int16", device=self._dispositivo,
                                          callback=self._callback)
            self._stream.start()
        with self._lock:
            self._partes, self._tamanho = [], 0
        self.gravando = True

    def parar(self) -> bytes:
        self.gravando = False
        with self._lock:
            return b"".join(self._partes)


def tem_cuda() -> bool:
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


class Transcritor:
    """dispositivo: "cuda", "cpu" ou "auto" (GPU se houver; se a GPU falhar ao carregar, cai para a CPU)."""

    def __init__(self, modelo="small", dispositivo="auto", vocabulario=""):
        self._vocabulario = vocabulario
        if dispositivo == "auto":
            if tem_cuda():
                try:
                    self._carregar(modelo, "cuda")
                    return
                except Exception as e:
                    print(f"GPU não funcionou ({type(e).__name__}: {e}); usando a CPU.")
            dispositivo = "cpu"
        self._carregar(modelo, dispositivo)

    def _carregar(self, modelo, dispositivo):
        from faster_whisper import WhisperModel
        if dispositivo == "cuda":
            preparar_cuda()
        tipo = "float16" if dispositivo == "cuda" else "int8"
        self._modelo = WhisperModel(modelo, device=dispositivo, compute_type=tipo)
        self.dispositivo = dispositivo
        self._rodar(np.zeros(TAXA_HZ, dtype=np.int16).tobytes(), vad=False)   # aquece (a 1ª passada é lenta)

    def __call__(self, pcm: bytes) -> tuple:
        """(texto, confiança 0..1, segundos) de PCM 16 kHz mono int16. Silêncio = texto vazio."""
        inicio = time.monotonic()
        if rms(pcm) < LIMIAR_RMS:
            return "", 0.0, 0.0
        texto, confianca = self._rodar(pcm, vad=True)
        if not texto:                                    # fala baixa ou curta que o VAD descartou
            texto, confianca = self._rodar(pcm, vad=False)
        return texto, confianca, round(time.monotonic() - inicio, 2)

    def _rodar(self, pcm: bytes, vad: bool):
        segmentos, _ = self._modelo.transcribe(wav(pcm), language="pt", beam_size=1, temperature=0.0,
                                               vad_filter=vad, vad_parameters=VAD if vad else None,
                                               initial_prompt=self._vocabulario, condition_on_previous_text=False,
                                               no_speech_threshold=0.6)
        segmentos = list(segmentos)
        texto = " ".join(s.text.strip() for s in segmentos).strip()
        confianca = math.exp(sum(s.avg_logprob for s in segmentos) / len(segmentos)) if segmentos else 0.0
        return texto, confianca


def rms(pcm: bytes) -> float:
    amostras = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    return float(np.sqrt(np.mean(amostras ** 2))) if len(amostras) else 0.0


def wav(pcm: bytes) -> io.BytesIO:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TAXA_HZ)
        w.writeframes(pcm)
    buffer.seek(0)
    return buffer
