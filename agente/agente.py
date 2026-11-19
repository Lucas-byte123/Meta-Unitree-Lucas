"""Agente Caramelo, passo 1: você digita, o Caramelo responde e manda ações para a ponte.

    python ponte.py --robo mock          # outro terminal; sem robô, só imprime
    python agente.py                     # ponte em ws://localhost:8765 (config/agente.yaml)
    python agente.py --voz               # Enter vazio grava, outro Enter transcreve e manda

Segurança (AGENTS.md):
- O agente nunca fala com o robô: manda ações da lista fechada para a ponte, que valida de novo
  e, por padrão, recusa andar e girar.
- Palavra de parar ("para", "pare", "stop"...) para o robô na hora, sem passar pelo LLM, e cancela
  o que estiver pendente (resposta do LLM e o resto de uma sequência).
- Heartbeat a cada 0,1 s: se este programa travar ou cair, a ponte para o robô.
- Sequências vão uma ação por vez, esperando a confirmação do robô; uma falha cancela o resto.
- Uma frase nova descarta a resposta pendente e o resto da sequência anterior.
"""
import asyncio
import json
import math
import os
import sys
import threading
import time
import unicodedata
import uuid
from pathlib import Path

import yaml

from cerebro import Cerebro, Claude, Gemini, Roteador

POSTURA = {"sentar": "sentado", "levantar": "de pé"}


def normalizar(texto: str) -> list:
    sem_acento = "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")
    return "".join(c if c.isalnum() else " " for c in sem_acento).split()


def e_parada(texto: str, palavras) -> bool:
    alvo = {normalizar(p)[0] for p in palavras}
    return any(p in alvo for p in normalizar(texto))


def carregar_env(caminho=".env"):
    """KEY=valor do .env para o ambiente, sem sobrescrever o que já existe."""
    if not os.path.exists(caminho):
        return
    with open(caminho, encoding="utf-8") as f:
        for linha in f:
            chave, _, valor = linha.strip().partition("=")
            if chave and not chave.startswith("#") and valor:
                os.environ.setdefault(chave.strip(), valor.strip())


def escrever_na_tela(texto):
    print(f"\r{texto}\n> ", end="", flush=True)


class Agente:
    def __init__(self, cfg: dict, cerebro: Cerebro, ws, escrever=escrever_na_tela, gravador=None, transcritor=None,
                 fala=None):
        self._cfg = cfg
        self._cerebro = cerebro
        self._ws = ws
        self.escrever = escrever
        self._gravador, self._transcritor = gravador, transcritor   # None = só texto
        self._fala = fala                                          # None = mudo
        self._pendentes = {}                  # id da ação -> Future do ack
        self._tarefa = None                   # turno em andamento (LLM e sequência)
        self._ultimo_truque = -math.inf
        self.postura = "desconhecida"
        self._log = Path(cfg["log"])
        self._log.parent.mkdir(parents=True, exist_ok=True)

    # conexão com a ponte ----------------------------------------------------------------
    async def heartbeat(self):
        try:
            while True:
                await self._ws.send(json.dumps({"tipo": "heartbeat"}))
                await asyncio.sleep(self._cfg["heartbeat_s"])
        except Exception:                      # conexão caiu: a ponte já para o robô sozinha
            pass

    async def ler_respostas(self):
        """Entrega cada ack a quem mandou a ação. Termina quando a ponte fecha a conexão."""
        try:
            async for bruto in self._ws:
                r = json.loads(bruto)
                futuro = self._pendentes.pop(r.get("id"), None)
                if futuro and not futuro.done():
                    futuro.set_result(r)
                elif not r.get("ok", True):
                    self.escrever(f"[ponte] {r.get('erro')}")
        except Exception:
            pass

    async def enviar_acao(self, acao: str) -> dict:
        mid = uuid.uuid4().hex[:8]
        futuro = asyncio.get_running_loop().create_future()
        self._pendentes[mid] = futuro
        await self._ws.send(json.dumps({"tipo": "acao", "acao": acao, "id": mid}))
        try:
            return await asyncio.wait_for(futuro, self._cfg["prazo_ack_s"])
        except asyncio.TimeoutError:
            return {"ok": False, "erro": "sem confirmação do robô"}
        finally:
            self._pendentes.pop(mid, None)

    # entrada ----------------------------------------------------------------------------
    async def tratar_linha(self, linha: str):
        linha = linha.strip()
        if not linha:
            return
        if e_parada(linha, self._cfg["palavras_parar"]):
            await self.parar_ja(linha)
            return
        self._cancelar()                       # frase nova: o pendente fica velho
        self._tarefa = asyncio.create_task(self._turno(linha))

    @property
    def tem_voz(self) -> bool:
        return self._gravador is not None

    async def alternar_gravacao(self):
        """Enter vazio: começa a gravar; o próximo para, transcreve e trata como se tivesse digitado."""
        if not self._gravador.gravando:
            self._cancelar()                   # vai falar: o Caramelo se cala
            self._gravador.iniciar()
            self.escrever("[gravando... fale e aperte Enter]")
            return
        pcm = self._gravador.parar()
        if len(pcm) / (2 * 16000) < self._cfg["voz"]["minimo_s"]:
            self.escrever("[gravação curta demais, ignorada]")
            return
        texto, confianca, segundos = await asyncio.to_thread(self._transcritor, pcm)
        if not texto:
            self.escrever("[não ouvi nada]")
            return
        self.escrever(f"[você disse, {segundos} s, confiança {confianca:.2f}] {texto}")
        await self.tratar_linha(texto)

    async def parar_ja(self, linha="parar"):
        self._cancelar()
        r = await self.enviar_acao("parar")
        self.escrever(f"[PARAR direto, sem LLM] {'ok' if r.get('ok') else r.get('erro')}")
        self._registrar({"texto": linha, "parar_direto": True, "ok": r.get("ok")})

    def _cancelar(self):
        """Corta a fala, descarta a resposta pendente e o resto da sequência (não para o robô)."""
        if self._fala:
            self._fala.parar()
        if self._tarefa and not self._tarefa.done():
            self._tarefa.cancel()
        self._tarefa = None

    async def esperar_turno(self):
        """Para os testes: espera o turno em andamento terminar."""
        if self._tarefa:
            await asyncio.gather(self._tarefa, return_exceptions=True)

    # turno ------------------------------------------------------------------------------
    async def _turno(self, linha: str):
        contexto = f"[Sua postura agora: {self.postura}]"
        r = await asyncio.to_thread(self._cerebro.responder, linha, contexto)
        # cancelado enquanto o LLM pensava: a resposta acima nunca chega aqui
        self._cerebro.lembrar(linha, r)
        extra = f"  ({r.modelo}, {r.segundos} s)" if r.modelo else "  (sem LLM)"
        self.escrever(f"Caramelo: {r.fala}  ações={r.acoes}{extra}")
        if self._fala:                     # fala e faz ao mesmo tempo
            asyncio.get_running_loop().run_in_executor(None, self._fala.falar, r.fala)
        for erro in r.erros:
            self.escrever(f"[LLM] {erro}")
        registro = {"texto": linha, "fala": r.fala, "acoes": r.acoes, "modelo": r.modelo,
                    "segundos": r.segundos, "erros": r.erros, "acks": []}
        try:
            await self._executar(r.acoes, registro["acks"])
        finally:
            self._registrar(registro)

    async def _executar(self, acoes, acks):
        for acao in acoes:
            if acao != "parar":
                espera = self._cfg["intervalo_truques_s"] - (time.monotonic() - self._ultimo_truque)
                if espera > 0:
                    await asyncio.sleep(espera)
                self._ultimo_truque = time.monotonic()
            r = await self.enviar_acao(acao)
            acks.append({"acao": acao, "ok": r.get("ok"), "erro": r.get("erro")})
            if not r.get("ok"):
                self.escrever(f"[robô] {acao} falhou: {r.get('erro')}; resto da sequência cancelado")
                return
            self.postura = POSTURA.get(acao, self.postura)
            self.escrever(f"[robô] {acao} ok")

    def _registrar(self, registro: dict):
        registro = {"hora": time.strftime("%Y-%m-%dT%H:%M:%S")} | registro
        with self._log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")


def ler_linhas(loop, fila):
    while True:
        try:
            linha = input("> ")
        except EOFError:
            linha = None
        loop.call_soon_threadsafe(fila.put_nowait, linha)
        if linha is None:
            return


async def main(caminho_cfg="config/agente.yaml", com_voz=False):
    import websockets

    carregar_env()
    with open(caminho_cfg, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    provedores = {}
    if os.environ.get("ANTHROPIC_API_KEY"):
        provedores["claude"] = Claude(os.environ["ANTHROPIC_API_KEY"])
    if os.environ.get("GEMINI_API_KEY"):
        provedores["gemini"] = Gemini(os.environ["GEMINI_API_KEY"])
    if not provedores:
        print("Falta ANTHROPIC_API_KEY ou GEMINI_API_KEY no .env")
        return
    cerebro = Cerebro(cfg, Roteador(provedores))
    gravador = transcritor = fala = None
    if cfg["fala"]["ligada"]:
        from fala import Fala
        try:
            fala = Fala(cfg["fala"]["voz_onnx"], cfg["fala"]["pronuncia"], saida=cfg["fala"].get("saida"))
            print(f"Voz do Caramelo saindo em: {fala.nome_saida}")
        except RuntimeError as e:          # caixa não achada: avisa e segue pela saída padrão
            print(f"Aviso: {e}")
            print("Usando a saída de som padrão do sistema.")
            fala = Fala(cfg["fala"]["voz_onnx"], cfg["fala"]["pronuncia"])
            print(f"Voz do Caramelo saindo em: {fala.nome_saida}")
    if com_voz:                            # carrega o Whisper antes de conectar (~12 s na GPU)
        from voz import Gravador, Transcritor
        v = cfg["voz"]
        print(f"Carregando o reconhecimento de fala ({v['modelo']}, {v['dispositivo']})...")
        transcritor = Transcritor(v["modelo"], v["dispositivo"], v["vocabulario"])
        print(f"Reconhecimento de fala na {transcritor.dispositivo.upper()}.")
        gravador = Gravador(v["microfone"], v["maximo_s"])
    try:
        ws = await websockets.connect(cfg["ponte"])
    except OSError as e:
        print(f"Não achei a ponte em {cfg['ponte']}: {e}\nRode antes: python ponte.py --robo mock")
        return
    async with ws:
        agente = Agente(cfg, cerebro, ws, gravador=gravador, transcritor=transcritor, fala=fala)
        modo = "Enter vazio grava, outro Enter manda; também dá para digitar" if com_voz else "Fale com ele digitando"
        print(f"Caramelo pronto ({', '.join(cfg['modelos'])}). {modo}. "
              f"Ações: {', '.join(cfg['acoes'])}. Palavra de parar: {', '.join(cfg['palavras_parar'])}. Ctrl+C sai.")
        fila = asyncio.Queue()
        threading.Thread(target=ler_linhas, args=(asyncio.get_running_loop(), fila), daemon=True).start()
        batimento = asyncio.create_task(agente.heartbeat())
        respostas = asyncio.create_task(agente.ler_respostas())
        try:
            while True:
                proxima = asyncio.create_task(fila.get())
                await asyncio.wait({proxima, respostas}, return_when=asyncio.FIRST_COMPLETED)
                if not proxima.done():
                    proxima.cancel()
                    print("\nA ponte fechou a conexão.")
                    return
                linha = proxima.result()
                if linha is None:
                    return
                if not linha.strip() and agente.tem_voz:
                    await agente.alternar_gravacao()
                else:
                    await agente.tratar_linha(linha)
        finally:
            agente._cancelar()
            batimento.cancel()
            respostas.cancel()
            await ws.close()               # a ponte para o robô quando o cliente sai


if __name__ == "__main__":
    try:
        asyncio.run(main(com_voz="--voz" in sys.argv[1:]))
    except KeyboardInterrupt:
        pass
    sys.stdout.flush()
    os._exit(0)                            # a thread do input() fica presa no stdin
