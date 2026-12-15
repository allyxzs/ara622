# ARA 622 — Fila de Tarefas
.PHONY: test demo grafico serve assets check clean

test:
	python3 -m unittest discover -s tests -v

demo:
	./bin/ara622 demo

grafico:
	./bin/ara622 grafico assets/grafico.svg

serve:
	./bin/ara622 serve

assets:
	python3 tools/make_assets.py

check: test
	./bin/ara622 demo
	./bin/ara622 grafico /tmp/grafico-622.svg
	diff assets/grafico.svg /tmp/grafico-622.svg

clean:
	find . -name __pycache__ -type d -exec rm -rf {} +
