PYTHON ?= python3
.PHONY: test demo validate benchmark

test:
	$(PYTHON) -m pytest -q

validate:
	@for f in examples/*.json; do $(PYTHON) -m gaussianart validate --design "$$f" || exit $$?; done

demo:
	mkdir -p output
	@for f in examples/*.json; do $(PYTHON) -m gaussianart generate --design "$$f" --output "output/$$(basename "$$f" .json).glb" --force || exit $$?; done

benchmark:
	$(PYTHON) tools/benchmark.py
