.PHONY: install test demo

install:
	pip install -r requirements.txt pytest

test:
	python -m pytest tests/ -q

demo:
	python -m eval_drift report --history examples/eval-history.jsonl --config examples/drift.yml --out-dir drift-report --fail-on never
