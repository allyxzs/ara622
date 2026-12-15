"""Servidor local do ARA 622 — só 127.0.0.1, stdlib."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .core import Fila, PORTA, VERSAO, fila_demo
from .web import HTML


def _demo_dict():
    fila, eventos = fila_demo()
    return {"agente": "ara622", "versao": VERSAO, "simulacao_local": True,
            "estatisticas": fila.estatisticas(), "eventos": eventos,
            "tarefas": [t.publica() for t in fila.tarefas]}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _json(self, obj, status=200):
        corpo = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        if self.path == "/":
            corpo = HTML.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)
        elif self.path == "/api/health":
            self._json({"ok": True, "agente": "ara622", "versao": VERSAO, "porta": PORTA})
        elif self.path == "/api/demo":
            self._json(_demo_dict())
        else:
            self._json({"erro": "rota não encontrada"}, 404)

    def do_POST(self):
        if self.path != "/api/simular":
            return self._json({"erro": "rota não encontrada"}, 404)
        try:
            tamanho = int(self.headers.get("Content-Length", 0))
            dados = json.loads(self.rfile.read(tamanho) or b"{}")
            fila = Fila()
            fila.enfileirar(str(dados.get("nome", "pacote")), str(dados.get("handler", "eco")),
                            dados.get("payload") or {}, prioridade=int(dados.get("prioridade", 5)),
                            max_tentativas=int(dados.get("max_tentativas", 3)),
                            atraso=int(dados.get("atraso", 0)))
            eventos = fila.avancar(int(dados.get("avancar", 120)))
            self._json({"simulacao_local": True, "estatisticas": fila.estatisticas(),
                        "eventos": eventos, "tarefas": [t.publica() for t in fila.tarefas]})
        except (ValueError, KeyError, TypeError) as exc:
            self._json({"erro": str(exc)}, 400)


def serve(porta=PORTA):
    servidor = ThreadingHTTPServer(("127.0.0.1", porta), Handler)
    print(f"ARA 622 — Fila de Tarefas em http://127.0.0.1:{porta} (Ctrl+C para parar)")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
