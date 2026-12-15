# ARA 622 — Fila de Tarefas

![Demonstração da Fila de Tarefas](assets/demo.gif)

<img src="assets/logo.svg" width="96" align="left" alt="Logo do ARA 622">

**Todo pacote carimbado, nenhuma tarefa perdida no caminho.**

A Fila de Tarefas é uma esteira local para trabalho em background: você
enfileira tarefas com **prioridade (0–9)**, **atraso**, **retry com backoff
exponencial** (5s, 10s, 20s… teto de 300s), **dead-letter** quando as
tentativas acabam, **chave de idempotência** para não duplicar trabalho e
**histórico completo** de cada pacote. O estado persiste num JSON local com
escrita atômica. Tudo roda na sua máquina, só com a biblioteca padrão do
Python — sem nuvem, sem conta, sem dependência.

> **Simulação rotulada e saída externa só com a sua ordem.** Demo, testes e
> a interface web usam um relógio simulado e handlers locais — nenhuma rede.
> O único handler que sai da máquina é o `webhook`, e ele só é aceito se
> você enfileirar explicitamente uma tarefa com a URL e
> `"confirmacao_externa": true`. Segredos (`token`, `senha`, `authorization`…)
> aparecem sempre mascarados (`••••9999`) na tela, nos logs e na API.

![Interface da Fila de Tarefas](assets/print.png)

## A esteira em números (demo offline, valores conferidos)

Seis pacotes entram na esteira em `t=0s` (o relatório é enfileirado duas
vezes com a mesma chave de idempotência e **não duplica**):

| Pacote | Prioridade | O que acontece |
|---|---|---|
| `t006 urgente` | 9 | passa na frente, conclui em t=0s |
| `t003 sincronizar-pastas` | 8 | falha em t=0s e t=5s (esperas de 5s e 10s), **conclui na 3ª tentativa em t=15s** |
| `t001 relatorio-diario` | 5 | soma 40 + 2 = **42**, conclui em t=0s |
| `t002 hash-do-backup` | 3 | SHA-256 de `backup-2026-12-15` = `d447b03c…e649758` (17 bytes) |
| `t004 importacao-quebrada` | 2 | falha 2 vezes e vai para a **dead-letter** em t=5s |
| `t005 lembrete-atrasado` | 1 | atraso de 30s, conclui em t=30s |

Placar: **6 tarefas · 5 concluídas · 1 morta · 9 tentativas · 3 retries**,
relógio simulado avançado até t=60s.

![Gráfico de tentativas por tarefa](assets/grafico.svg)

## Como rodar

Só Python 3.10+ da biblioteca padrão — nenhuma dependência.

```bash
./bin/ara622 demo                                   # demonstração offline determinística
./bin/ara622 enfileirar --arquivo exemplo/tarefas.json   # enfileira no estado local
./bin/ara622 executar --avancar 60                  # processa avançando o relógio simulado
./bin/ara622 listar                                 # tarefas + histórico (segredos mascarados)
./bin/ara622 cancelar t004                          # cancela uma pendente
./bin/ara622 limpar-mortas                          # esvazia a dead-letter
./bin/ara622 grafico                                # regenera assets/grafico.svg
./bin/ara622 serve                                  # http://127.0.0.1:6220
```

O estado mora em `ara622-fila.json` na pasta atual (mude com `--estado`).
Handlers locais: `eco`, `soma`, `hash` (SHA-256), `falhar_ate` e
`sempre_falha` (para testar retry/dead-letter) e `webhook` (externo, só
com URL e confirmação explícitas suas — ver acima). O arquivo
[`exemplo/tarefas.json`](exemplo/tarefas.json) traz 4 tarefas prontas:
enfileirar e executar com `--avancar 60` conclui as 4 (5 tentativas,
1 retry).

## Interface web

Em `http://127.0.0.1:6220` (só localhost) fica a esteira da fábrica:
cinta rolante com roletes, pacotes de papelão com carimbo de estado
(CONCLUÍDA, MORTA…), prancheta com o registro da demo e um formulário
para despachar um pacote de simulação (nome, handler, prioridade, número
de falhas) e ver o retry acontecer — tudo local.

## API JSON

| Rota | O que faz |
|---|---|
| `GET /api/health` | saúde do agente |
| `GET /api/demo` | estatísticas, eventos e tarefas da demo (simulação local) |
| `POST /api/simular` | simula uma tarefa `{nome, handler, payload, prioridade}` offline |

## Testes

```bash
make test    # 11 testes: backoff, prioridade, retry, dead-letter,
             # idempotência, máscara de segredos, persistência, servidor
make check   # testes + demo + gráfico byte a byte
```

## Privacidade

Local e privado: o servidor escuta só em `127.0.0.1`, não há CDN, fonte
externa nem telemetria. A única saída de rede possível é o handler
`webhook` com URL e confirmação que **você** indicar numa tarefa.

## Licença

MIT — veja [LICENSE](LICENSE). Copyright (c) 2026 allyxzs.
