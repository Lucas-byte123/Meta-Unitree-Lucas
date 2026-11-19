"""Cérebro do Caramelo: LLM com persona e fatos do CEIA, saída estruturada {"fala", "acoes"}.

Padrão do cerebro.py do teleop-g1-agent: as ações só podem vir de uma lista fechada (enum na saída
estruturada) e são conferidas de novo aqui. O cérebro nunca fala com o robô; quem manda para a
ponte é o agente.py.

O LLM fica atrás de um objeto com gerar(modelo, sistema, mensagens, esquema, timeout_s) -> str (JSON),
para trocar de provedor (hoje Gemini) e para os testes usarem um falso.
"""
import json
import re
import time
from dataclasses import dataclass, field

NAO_ENTENDI = "Au? Não entendi direito. Pode repetir?"
SEM_RESPOSTA = "Au, meu cérebro travou um pouquinho. Pode repetir?"
MAX_FRASES = 2


@dataclass
class Resposta:
    fala: str
    acoes: list
    modelo: str = ""
    segundos: float = 0.0
    erros: list = field(default_factory=list)   # modelos que falharam antes deste


def limpar(texto: str) -> str:
    """Sem markdown e no máximo MAX_FRASES frases (o modelo às vezes se estende)."""
    texto = re.sub(r"[*_`#]+", "", texto)
    texto = re.sub(r"\s{2,}", " ", texto).strip()
    return " ".join(re.split(r"(?<=[.!?])\s+", texto)[:MAX_FRASES])


class Gemini:
    """Cliente do Gemini (google-genai). Importado só aqui, para os testes não precisarem dele."""

    def __init__(self, api_key: str):
        from google import genai
        self._genai = genai
        self._chave = api_key
        self._clientes = {}

    def _cliente(self, timeout_s: float):
        if timeout_s not in self._clientes:
            from google.genai import types
            self._clientes[timeout_s] = self._genai.Client(
                api_key=self._chave,
                # v1beta: os aliases (gemini-flash-lite-latest) e os modelos novos só existem nela
                http_options=types.HttpOptions(api_version="v1beta", timeout=int(timeout_s * 1000)))
        return self._clientes[timeout_s]

    def gerar(self, modelo, sistema, mensagens, esquema, timeout_s, temperatura=0.5) -> str:
        from google.genai import types
        conteudo = [types.Content(role="model" if papel == "assistant" else "user", parts=[types.Part(text=texto)])
                    for papel, texto in mensagens]
        r = self._cliente(timeout_s).models.generate_content(
            model=modelo, contents=conteudo,
            config=types.GenerateContentConfig(system_instruction=sistema, temperature=temperatura,
                                               response_mime_type="application/json", response_schema=esquema))
        return r.text or ""


class Claude:
    """Cliente do Claude (anthropic). No Haiku 5.5 o pensamento desliga só com esforço high ou abaixo,
    e temperatura fora do padrão dá 400: por isso a temperatura é ignorada aqui."""

    def __init__(self, api_key: str):
        import anthropic
        self._anthropic = anthropic
        self._chave = api_key
        self._clientes = {}

    def gerar(self, modelo, sistema, mensagens, esquema, timeout_s, temperatura=0.5) -> str:
        if timeout_s not in self._clientes:   # sem retry: quem tenta de novo é a lista de modelos
            self._clientes[timeout_s] = self._anthropic.Anthropic(api_key=self._chave, timeout=timeout_s,
                                                                  max_retries=0)
        r = self._clientes[timeout_s].messages.create(
            model=modelo, max_tokens=400, system=sistema,
            messages=[{"role": papel, "content": texto} for papel, texto in mensagens],
            thinking={"type": "disabled"},
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": esquema_json(esquema)}})
        if r.stop_reason == "refusal":
            return ""                         # vira "não entendi", sem ação
        return next((b.text for b in r.content if b.type == "text"), "")


def esquema_json(esquema: dict) -> dict:
    """Esquema no formato do Gemini (OBJECT, maxItems) -> JSON Schema do Claude (minúsculo, sem maxItems)."""
    if isinstance(esquema, dict):
        novo = {k: esquema_json(v) for k, v in esquema.items() if k != "maxItems"}
        if isinstance(novo.get("type"), str):
            novo["type"] = novo["type"].lower()
        if novo.get("type") == "object":
            novo["additionalProperties"] = False
        return novo
    if isinstance(esquema, list):
        return [esquema_json(v) for v in esquema]
    return esquema


class Roteador:
    """Escolhe o provedor pelo nome do modelo (claude-... ou gemini-...). Provedor sem chave fica de fora."""

    def __init__(self, provedores: dict):
        self._provedores = provedores

    def gerar(self, modelo, *args, **kwargs) -> str:
        provedor = self._provedores.get(modelo.split("-")[0])
        if provedor is None:
            raise RuntimeError(f"sem chave para {modelo}")
        return provedor.gerar(modelo, *args, **kwargs)


class Cerebro:
    def __init__(self, cfg: dict, llm):
        self._cfg = cfg
        self._llm = llm
        with open(cfg["persona"], encoding="utf-8") as f:
            persona = f.read()
        with open(cfg["fatos"], encoding="utf-8") as f:
            fatos = f.read()
        self._sistema = f"{persona}\n\nFATOS ATUALIZADOS\n{fatos}"
        self.acoes = list(cfg["acoes"])
        self._historico = []                     # [(papel, texto)], só pedidos e respostas enviadas

    def esquema(self) -> dict:
        # o Gemini não aceita "" num enum: a lista vazia é o "nenhuma ação"
        return {"type": "OBJECT",
                "properties": {"fala": {"type": "STRING"},
                               "acoes": {"type": "ARRAY", "items": {"type": "STRING", "enum": self.acoes},
                                         "maxItems": self._cfg["max_acoes"]}},
                "required": ["fala", "acoes"]}

    def responder(self, texto: str, contexto: str = "") -> Resposta:
        """Tenta os modelos em ordem. Nunca levanta exceção: sem LLM, a resposta é só fala, sem ação."""
        pedido = "\n".join(p for p in (contexto, f"[Seu dono disse]: {texto}") if p)
        mensagens = self._historico + [("user", pedido)]
        erros = []
        for modelo in self._cfg["modelos"]:
            inicio = time.monotonic()
            try:
                bruto = self._llm.gerar(modelo, self._sistema, mensagens, self.esquema(),
                                        self._cfg["timeout_s"], self._cfg.get("temperatura", 0.5))
            except Exception as e:                # 429, 503, timeout, rede...
                erros.append(f"{modelo}: {type(e).__name__}: {str(e)[:120]}")
                continue
            r = self.interpretar(bruto)
            r.modelo, r.segundos, r.erros = modelo, round(time.monotonic() - inicio, 2), erros
            return r
        return Resposta(SEM_RESPOSTA, [], erros=erros)

    def interpretar(self, bruto: str) -> Resposta:
        """Confere tudo de novo: ação fora da lista some, a lista é cortada em max_acoes."""
        try:
            dados = json.loads(bruto)
        except (json.JSONDecodeError, TypeError):
            return Resposta(NAO_ENTENDI, [])
        if not isinstance(dados, dict):
            return Resposta(NAO_ENTENDI, [])
        acoes = dados.get("acoes")
        acoes = [a for a in acoes if a in self.acoes] if isinstance(acoes, list) else []
        fala = dados.get("fala")
        fala = limpar(fala) if isinstance(fala, str) else ""
        return Resposta(fala or NAO_ENTENDI, acoes[:self._cfg["max_acoes"]])

    def lembrar(self, texto: str, resposta: Resposta):
        """Só o que foi de fato respondido entra no histórico (com as ações, para ele saber o que fez)."""
        dito = json.dumps({"fala": resposta.fala, "acoes": resposta.acoes}, ensure_ascii=False)
        self._historico += [("user", f"[Seu dono disse]: {texto}"), ("assistant", dito)]
        self._historico = self._historico[-2 * self._cfg["historico_turnos"]:]
