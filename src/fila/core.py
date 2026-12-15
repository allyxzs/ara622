"""Núcleo do ARA 622 — Fila de Tarefas local com retry e histórico.

Máquina de estados: pendente -> executando -> concluida
                              \\-> aguardando_retry -> executando ...
                              \\-> morta (dead-letter, tentativas esgotadas)
pendente/aguardando_retry -> cancelada

Relógio simulado determinístico (segundos inteiros) para demo/testes:
nenhuma espera real, nenhuma rede. O handler ``webhook`` é a única saída
externa e só roda se o usuário enfileirar explicitamente uma tarefa com
URL e ``confirmacao_externa: true`` — nunca na demo nem nos testes.
Segredos (token/senha/authorization/chave) são mascarados em toda saída.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.request
from dataclasses import dataclass, field, asdict

VERSAO = "1.0.0"
PORTA = 6220
BASE_BACKOFF = 5
TETO_BACKOFF = 300
CHAVES_SEGREDO = ("token", "senha", "secret", "authorization", "chave", "api_key", "password")
HANDLERS = ("eco", "soma", "hash", "falhar_ate", "sempre_falha", "webhook")


def mascarar(valor, chave=""):
    """Mascara segredos recursivamente: 'segredo1234' -> '••••1234'."""
    if any(s in chave.lower() for s in CHAVES_SEGREDO) and isinstance(valor, str):
        return "••••" + valor[-4:] if len(valor) > 4 else "••••"
    if isinstance(valor, dict):
        return {k: mascarar(v, k) for k, v in valor.items()}
    if isinstance(valor, list):
        return [mascarar(v, chave) for v in valor]
    return valor


def atraso_retry(tentativa: int, base: int = BASE_BACKOFF, teto: int = TETO_BACKOFF) -> int:
    """Backoff exponencial determinístico: 5, 10, 20, 40... até o teto."""
    if tentativa < 1:
        raise ValueError("tentativa deve ser >= 1")
    return min(teto, base * (2 ** (tentativa - 1)))


@dataclass
class Tarefa:
    id: str
    nome: str
    handler: str
    payload: dict = field(default_factory=dict)
    prioridade: int = 5
    max_tentativas: int = 3
    estado: str = "pendente"
    tentativas: int = 0
    agendada_para: int = 0
    criada_em: int = 0
    concluida_em: int | None = None
    resultado: object = None
    ultimo_erro: str | None = None
    chave_idempotencia: str | None = None
    historico: list = field(default_factory=list)

    def publica(self) -> dict:
        d = asdict(self)
        d["payload"] = mascarar(self.payload)
        d["resultado"] = mascarar(self.resultado)
        return d


class Fila:
    def __init__(self):
        self.tarefas: list[Tarefa] = []
        self.agora = 0
        self._seq = 0

    # ---------- enfileirar ----------
    def enfileirar(self, nome, handler, payload=None, prioridade=5,
                   max_tentativas=3, atraso=0, chave_idempotencia=None) -> Tarefa:
        if handler not in HANDLERS:
            raise ValueError(f"handler desconhecido: {handler!r} (válidos: {', '.join(HANDLERS)})")
        if not (0 <= prioridade <= 9):
            raise ValueError("prioridade deve estar entre 0 e 9")
        if max_tentativas < 1:
            raise ValueError("max_tentativas deve ser >= 1")
        if atraso < 0:
            raise ValueError("atraso não pode ser negativo")
        payload = dict(payload or {})
        if handler == "webhook":
            url = payload.get("url", "")
            if not re.match(r"^https?://", url):
                raise ValueError("webhook exige payload.url http(s) indicada pelo usuário")
            if payload.get("confirmacao_externa") is not True:
                raise ValueError("webhook exige confirmacao_externa=true (saída externa explícita)")
        if chave_idempotencia:
            for t in self.tarefas:
                if t.chave_idempotencia == chave_idempotencia and t.estado != "cancelada":
                    return t  # idempotente: não duplica
        self._seq += 1
        t = Tarefa(id=f"t{self._seq:03d}", nome=nome, handler=handler, payload=payload,
                   prioridade=prioridade, max_tentativas=max_tentativas,
                   agendada_para=self.agora + atraso, criada_em=self.agora,
                   chave_idempotencia=chave_idempotencia)
        t.historico.append({"t": self.agora, "evento": "enfileirada",
                            "detalhe": f"prioridade {prioridade}, agenda t={t.agendada_para}s"})
        self.tarefas.append(t)
        return t

    # ---------- handlers locais ----------
    def _executar_handler(self, t: Tarefa):
        p = t.payload
        if t.handler == "eco":
            return {"eco": p.get("texto", "")}
        if t.handler == "soma":
            return {"soma": p["a"] + p["b"]}
        if t.handler == "hash":
            texto = str(p.get("texto", ""))
            return {"sha256": hashlib.sha256(texto.encode()).hexdigest(), "bytes": len(texto.encode())}
        if t.handler == "falhar_ate":
            if t.tentativas <= int(p.get("vezes", 1)):
                raise RuntimeError(f"falha transitória simulada (tentativa {t.tentativas})")
            return {"ok": True, "apos_tentativas": t.tentativas}
        if t.handler == "sempre_falha":
            raise RuntimeError("falha permanente simulada")
        if t.handler == "webhook":  # só com URL+confirmação do usuário
            corpo = json.dumps(mascarar(p.get("dados", {}))).encode()
            req = urllib.request.Request(p["url"], data=corpo, method="POST",
                                         headers={"Content-Type": "application/json"})
            if p.get("token"):
                req.add_header("Authorization", "Bearer " + p["token"])
            with urllib.request.urlopen(req, timeout=10) as resp:  # noqa: S310 (URL do usuário)
                return {"status_http": resp.status, "url": p["url"], "token": mascarar(p.get("token", ""), "token")}
        raise ValueError(t.handler)

    # ---------- processar ----------
    def _devidas(self):
        return sorted(
            (t for t in self.tarefas
             if t.estado in ("pendente", "aguardando_retry") and t.agendada_para <= self.agora),
            key=lambda t: (-t.prioridade, t.agendada_para, t.id))

    def processar_devidas(self) -> list[dict]:
        eventos = []
        while True:
            devidas = self._devidas()
            if not devidas:
                return eventos
            t = devidas[0]
            t.estado = "executando"
            t.tentativas += 1
            try:
                t.resultado = self._executar_handler(t)
                t.estado = "concluida"
                t.concluida_em = self.agora
                t.ultimo_erro = None
                ev = {"t": self.agora, "tarefa": t.id, "evento": "concluida",
                      "tentativa": t.tentativas, "resultado": mascarar(t.resultado)}
            except Exception as exc:  # falha do handler vira retry ou dead-letter
                t.ultimo_erro = str(exc)
                if t.tentativas >= t.max_tentativas:
                    t.estado = "morta"
                    ev = {"t": self.agora, "tarefa": t.id, "evento": "morta",
                          "tentativa": t.tentativas, "erro": str(exc)}
                else:
                    espera = atraso_retry(t.tentativas)
                    t.estado = "aguardando_retry"
                    t.agendada_para = self.agora + espera
                    ev = {"t": self.agora, "tarefa": t.id, "evento": "retry",
                          "tentativa": t.tentativas, "erro": str(exc),
                          "proxima_em": t.agendada_para, "espera_s": espera}
            t.historico.append({k: v for k, v in ev.items() if k != "tarefa"})
            eventos.append(ev)

    def avancar(self, segundos: int) -> list[dict]:
        """Avança o relógio simulado processando tudo que vencer no caminho."""
        if segundos < 0:
            raise ValueError("segundos não pode ser negativo")
        limite = self.agora + segundos
        eventos = self.processar_devidas()
        while True:
            futuras = [t.agendada_para for t in self.tarefas
                       if t.estado in ("pendente", "aguardando_retry") and t.agendada_para <= limite]
            if not futuras:
                break
            self.agora = min(futuras)
            eventos += self.processar_devidas()
        self.agora = limite
        return eventos

    def cancelar(self, tarefa_id: str) -> Tarefa:
        for t in self.tarefas:
            if t.id == tarefa_id:
                if t.estado not in ("pendente", "aguardando_retry"):
                    raise ValueError(f"tarefa {tarefa_id} em estado {t.estado} não pode ser cancelada")
                t.estado = "cancelada"
                t.historico.append({"t": self.agora, "evento": "cancelada", "detalhe": "pelo usuário"})
                return t
        raise KeyError(f"tarefa não encontrada: {tarefa_id}")

    def limpar_mortas(self) -> int:
        antes = len(self.tarefas)
        self.tarefas = [t for t in self.tarefas if t.estado != "morta"]
        return antes - len(self.tarefas)

    # ---------- relatório / persistência ----------
    def estatisticas(self) -> dict:
        por_estado = {}
        for t in self.tarefas:
            por_estado[t.estado] = por_estado.get(t.estado, 0) + 1
        tentativas = sum(t.tentativas for t in self.tarefas)
        return {
            "total": len(self.tarefas),
            "por_estado": por_estado,
            "concluidas": por_estado.get("concluida", 0),
            "mortas": por_estado.get("morta", 0),
            "tentativas": tentativas,
            "retries": sum(1 for t in self.tarefas for h in t.historico if h["evento"] == "retry"),
            "relogio_s": self.agora,
            "taxa_sucesso": round(por_estado.get("concluida", 0) / len(self.tarefas), 4) if self.tarefas else 0.0,
        }

    def para_dict(self) -> dict:
        return {"agora": self.agora, "seq": self._seq,
                "tarefas": [t.publica() for t in self.tarefas]}

    def salvar(self, caminho: str):
        tmp = caminho + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"agora": self.agora, "seq": self._seq,
                       "tarefas": [asdict(t) for t in self.tarefas]}, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, caminho)  # escrita atômica

    @classmethod
    def carregar(cls, caminho: str) -> "Fila":
        fila = cls()
        if not os.path.exists(caminho):
            return fila
        with open(caminho, encoding="utf-8") as fh:
            dados = json.load(fh)
        fila.agora = dados.get("agora", 0)
        fila._seq = dados.get("seq", 0)
        fila.tarefas = [Tarefa(**t) for t in dados.get("tarefas", [])]
        return fila


def fila_demo() -> tuple[Fila, list[dict]]:
    """Demo determinística offline: 6 pacotes na esteira, relógio simulado."""
    fila = Fila()
    fila.enfileirar("relatorio-diario", "soma", {"a": 40, "b": 2}, prioridade=5,
                    chave_idempotencia="relatorio-2026-12-15")
    fila.enfileirar("hash-do-backup", "hash", {"texto": "backup-2026-12-15"}, prioridade=3)
    fila.enfileirar("sincronizar-pastas", "falhar_ate", {"vezes": 2}, prioridade=8, max_tentativas=3)
    fila.enfileirar("importacao-quebrada", "sempre_falha", {}, prioridade=2, max_tentativas=2)
    fila.enfileirar("lembrete-atrasado", "eco", {"texto": "revisar a fila"}, prioridade=1, atraso=30)
    fila.enfileirar("urgente", "eco", {"texto": "passa na frente"}, prioridade=9)
    # idempotência: mesma chave não duplica o pacote
    fila.enfileirar("relatorio-diario", "soma", {"a": 40, "b": 2}, prioridade=5,
                    chave_idempotencia="relatorio-2026-12-15")
    eventos = fila.avancar(60)
    return fila, eventos


def grafico_svg(fila: Fila | None = None) -> str:
    """Gráfico determinístico: tentativas por tarefa (carimbos no pacote)."""
    if fila is None:
        fila, _ = fila_demo()
    tarefas = fila.tarefas
    largura, altura = 820, 420
    maximo = max((t.tentativas for t in tarefas), default=1) or 1
    cores = {"concluida": "#2e7d4f", "morta": "#b03a2e", "pendente": "#c98a1b",
             "aguardando_retry": "#c98a1b", "cancelada": "#777777", "executando": "#31597f"}
    partes = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{largura}" height="{altura}" viewBox="0 0 {largura} {altura}">',
        '<rect width="820" height="420" fill="#f4ead8"/>',
        '<text x="36" y="44" font-family="monospace" font-size="24" fill="#3a2c1c">ARA 622 — tentativas por tarefa</text>',
        '<text x="36" y="70" font-family="monospace" font-size="14" fill="#6b5836">esteira da demo · verde = concluída · vermelho = dead-letter</text>',
    ]
    x0, base, area_h = 70, 360, 240
    passo = 700 // max(len(tarefas), 1)
    for i, t in enumerate(tarefas):
        h = int(area_h * t.tentativas / maximo)
        x = x0 + i * passo
        partes.append(f'<rect x="{x}" y="{base - h}" width="{passo - 26}" height="{h}" fill="{cores.get(t.estado, "#31597f")}"/>')
        partes.append(f'<text x="{x + (passo - 26) // 2}" y="{base - h - 10}" text-anchor="middle" font-family="monospace" font-size="20" fill="#3a2c1c">{t.tentativas}</text>')
        partes.append(f'<text x="{x + (passo - 26) // 2}" y="{base + 24}" text-anchor="middle" font-family="monospace" font-size="11" fill="#3a2c1c">{t.nome}</text>')
        partes.append(f'<text x="{x + (passo - 26) // 2}" y="{base + 42}" text-anchor="middle" font-family="monospace" font-size="11" fill="#6b5836">{t.estado}</text>')
    partes.append(f'<line x1="50" y1="{base}" x2="790" y2="{base}" stroke="#3a2c1c" stroke-width="3"/>')
    partes.append("</svg>")
    return "\n".join(partes) + "\n"
