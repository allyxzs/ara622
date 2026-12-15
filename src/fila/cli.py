"""CLI do ARA 622 — Fila de Tarefas."""
import argparse
import json
import sys

from .core import Fila, PORTA, VERSAO, fila_demo, grafico_svg, mascarar
from .server import serve

ESTADO_PADRAO = "ara622-fila.json"


def _imprime_demo():
    fila, eventos = fila_demo()
    est = fila.estatisticas()
    print("ARA 622 — Fila de Tarefas (demo offline, relógio simulado)")
    print("Simulação local rotulada: nenhum handler externo é chamado.")
    for ev in eventos:
        extra = ""
        if ev["evento"] == "retry":
            extra = f" → nova tentativa em t={ev['proxima_em']}s (espera {ev['espera_s']}s)"
        if ev["evento"] == "concluida":
            extra = f" → {json.dumps(ev['resultado'], ensure_ascii=False)}"
        if ev["evento"] == "morta":
            extra = f" → dead-letter ({ev['erro']})"
        print(f"  t={ev['t']:>2}s {ev['tarefa']} tentativa {ev['tentativa']}: {ev['evento']}{extra}")
    print(f"Total: {est['total']} tarefas · {est['concluidas']} concluídas · {est['mortas']} morta(s) · "
          f"{est['tentativas']} tentativas · {est['retries']} retries · relógio final t={est['relogio_s']}s")
    print("A chave de idempotência repetida não duplicou o relatório (6 pacotes, não 7).")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ara622", description="Fila de Tarefas local com retry e histórico (ARA 622)")
    parser.add_argument("--version", action="version", version=f"ara622 {VERSAO}")
    sub = parser.add_subparsers(dest="comando")
    sub.add_parser("demo", help="demonstração offline determinística")
    g = sub.add_parser("grafico", help="gera o gráfico SVG")
    g.add_argument("arquivo", nargs="?", default="assets/grafico.svg")
    s = sub.add_parser("serve", help="sobe a esteira web local")
    s.add_argument("--porta", type=int, default=PORTA)
    e = sub.add_parser("enfileirar", help="enfileira tarefas de um JSON no estado local")
    e.add_argument("--arquivo", required=True, help="JSON: lista de {nome, handler, payload, prioridade...}")
    e.add_argument("--estado", default=ESTADO_PADRAO)
    x = sub.add_parser("executar", help="processa a fila do estado avançando o relógio simulado")
    x.add_argument("--estado", default=ESTADO_PADRAO)
    x.add_argument("--avancar", type=int, default=60)
    l = sub.add_parser("listar", help="lista tarefas e histórico do estado (segredos mascarados)")
    l.add_argument("--estado", default=ESTADO_PADRAO)
    c = sub.add_parser("cancelar", help="cancela uma tarefa pendente")
    c.add_argument("id")
    c.add_argument("--estado", default=ESTADO_PADRAO)
    m = sub.add_parser("limpar-mortas", help="remove a dead-letter do estado")
    m.add_argument("--estado", default=ESTADO_PADRAO)
    args = parser.parse_args(argv)

    try:
        if args.comando in (None, "demo"):
            _imprime_demo()
        elif args.comando == "grafico":
            with open(args.arquivo, "w", encoding="utf-8") as fh:
                fh.write(grafico_svg())
            print(f"gráfico escrito em {args.arquivo}")
        elif args.comando == "serve":
            serve(args.porta)
        elif args.comando == "enfileirar":
            fila = Fila.carregar(args.estado)
            with open(args.arquivo, encoding="utf-8") as fh:
                itens = json.load(fh)
            for item in itens:
                t = fila.enfileirar(item["nome"], item["handler"], item.get("payload"),
                                    prioridade=item.get("prioridade", 5),
                                    max_tentativas=item.get("max_tentativas", 3),
                                    atraso=item.get("atraso", 0),
                                    chave_idempotencia=item.get("chave_idempotencia"))
                print(f"enfileirada {t.id} {t.nome} ({t.handler}, prioridade {t.prioridade}) "
                      f"payload={json.dumps(mascarar(t.payload), ensure_ascii=False)}")
            fila.salvar(args.estado)
        elif args.comando == "executar":
            fila = Fila.carregar(args.estado)
            eventos = fila.avancar(args.avancar)
            for ev in eventos:
                print(f"t={ev['t']}s {ev['tarefa']} tentativa {ev['tentativa']}: {ev['evento']}")
            print(json.dumps(fila.estatisticas(), ensure_ascii=False))
            fila.salvar(args.estado)
        elif args.comando == "listar":
            fila = Fila.carregar(args.estado)
            print(json.dumps(fila.para_dict(), ensure_ascii=False, indent=2))
        elif args.comando == "cancelar":
            fila = Fila.carregar(args.estado)
            t = fila.cancelar(args.id)
            fila.salvar(args.estado)
            print(f"cancelada {t.id} {t.nome}")
        elif args.comando == "limpar-mortas":
            fila = Fila.carregar(args.estado)
            n = fila.limpar_mortas()
            fila.salvar(args.estado)
            print(f"{n} tarefa(s) morta(s) removida(s)")
    except (ValueError, KeyError, FileNotFoundError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
