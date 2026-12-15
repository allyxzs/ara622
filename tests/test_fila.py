import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from fila.core import Fila, atraso_retry, fila_demo, grafico_svg, mascarar
from fila.server import Handler


class TestNucleo(unittest.TestCase):
    def test_backoff_exponencial_com_teto(self):
        self.assertEqual([atraso_retry(i) for i in range(1, 6)], [5, 10, 20, 40, 80])
        self.assertEqual(atraso_retry(20), 300)
        with self.assertRaises(ValueError):
            atraso_retry(0)

    def test_demo_valores_fixos(self):
        fila, eventos = fila_demo()
        est = fila.estatisticas()
        self.assertEqual(est["total"], 6)  # idempotência não duplicou
        self.assertEqual(est["concluidas"], 5)
        self.assertEqual(est["mortas"], 1)
        self.assertEqual(est["tentativas"], 9)
        self.assertEqual(est["retries"], 3)
        self.assertEqual(est["relogio_s"], 60)
        por_nome = {t.nome: t for t in fila.tarefas}
        self.assertEqual(por_nome["relatorio-diario"].resultado, {"soma": 42})
        self.assertEqual(por_nome["sincronizar-pastas"].tentativas, 3)
        self.assertEqual(por_nome["sincronizar-pastas"].concluida_em, 15)
        self.assertEqual(por_nome["importacao-quebrada"].estado, "morta")
        self.assertEqual(por_nome["lembrete-atrasado"].concluida_em, 30)
        # prioridade: urgente (9) é o primeiro evento
        self.assertEqual(eventos[0]["tarefa"], por_nome["urgente"].id)

    def test_prioridade_e_atraso(self):
        fila = Fila()
        fila.enfileirar("baixa", "eco", {"texto": "b"}, prioridade=1)
        fila.enfileirar("alta", "eco", {"texto": "a"}, prioridade=9)
        fila.enfileirar("depois", "eco", {"texto": "d"}, prioridade=9, atraso=10)
        eventos = fila.avancar(0)
        self.assertEqual([e["tarefa"] for e in eventos], ["t002", "t001"])
        self.assertEqual(fila.tarefas[2].estado, "pendente")
        fila.avancar(10)
        self.assertEqual(fila.tarefas[2].estado, "concluida")

    def test_retry_e_dead_letter(self):
        fila = Fila()
        t = fila.enfileirar("quebrada", "sempre_falha", {}, max_tentativas=2)
        fila.avancar(0)
        self.assertEqual((t.estado, t.agendada_para), ("aguardando_retry", 5))
        fila.avancar(5)
        self.assertEqual((t.estado, t.tentativas), ("morta", 2))
        self.assertEqual(fila.limpar_mortas(), 1)

    def test_cancelar(self):
        fila = Fila()
        t = fila.enfileirar("x", "eco", {}, atraso=50)
        fila.cancelar(t.id)
        self.assertEqual(t.estado, "cancelada")
        fila.avancar(100)
        self.assertEqual(t.tentativas, 0)
        with self.assertRaises(KeyError):
            fila.cancelar("t999")

    def test_validacoes_e_webhook_explicito(self):
        fila = Fila()
        with self.assertRaises(ValueError):
            fila.enfileirar("x", "inexistente")
        with self.assertRaises(ValueError):
            fila.enfileirar("x", "eco", {}, prioridade=10)
        with self.assertRaises(ValueError):  # sem confirmação externa, não enfileira
            fila.enfileirar("x", "webhook", {"url": "https://exemplo.org/hook"})
        with self.assertRaises(ValueError):
            fila.enfileirar("x", "webhook", {"confirmacao_externa": True})

    def test_mascara_segredos(self):
        self.assertEqual(mascarar({"token": "abc123456", "nome": "ok"}),
                         {"token": "••••3456", "nome": "ok"})
        fila = Fila()
        t = fila.enfileirar("w", "webhook",
                            {"url": "https://exemplo.org/h", "token": "segredo9999",
                             "confirmacao_externa": True})
        self.assertNotIn("segredo9999", json.dumps(t.publica()))
        self.assertIn("••••9999", json.dumps(t.publica(), ensure_ascii=False))

    def test_persistencia_atomica(self):
        fila, _ = fila_demo()
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "estado.json")
            fila.salvar(caminho)
            de_volta = Fila.carregar(caminho)
            self.assertEqual(de_volta.estatisticas(), fila.estatisticas())
            self.assertFalse(os.path.exists(caminho + ".tmp"))

    def test_grafico_deterministico(self):
        self.assertEqual(grafico_svg(), grafico_svg())
        self.assertIn("sincronizar-pastas", grafico_svg())


class TestServidor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.porta = cls.servidor.server_address[1]
        cls.thread = threading.Thread(target=cls.servidor.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()

    def _get(self, rota):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.porta}{rota}", timeout=5) as r:
            return r.status, r.read().decode()

    def test_health_e_ui(self):
        status, corpo = self._get("/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(corpo)["ok"])
        status, corpo = self._get("/")
        self.assertIn("esteira", corpo.lower())

    def test_demo_e_simular(self):
        _, corpo = self._get("/api/demo")
        dados = json.loads(corpo)
        self.assertEqual(dados["estatisticas"]["concluidas"], 5)
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.porta}/api/simular",
            data=json.dumps({"nome": "p", "handler": "falhar_ate",
                             "payload": {"vezes": 1}}).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=5) as r:
            sim = json.loads(r.read())
        self.assertEqual(sim["tarefas"][0]["estado"], "concluida")
        self.assertEqual(sim["tarefas"][0]["tentativas"], 2)


if __name__ == "__main__":
    unittest.main()
