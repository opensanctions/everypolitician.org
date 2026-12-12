.PHONY: check lint typecheck format territory-base regime-data mysociety-ep

check: lint typecheck

lint:
	ruff check .
	ruff format --check .

typecheck:
	mypy

format:
	ruff check --fix .
	ruff format .

territory-base:
	python -m jobs.territory_base

regime-data:
	python -m jobs.regime_data

mysociety-ep:
	python -m jobs.mysociety_ep
