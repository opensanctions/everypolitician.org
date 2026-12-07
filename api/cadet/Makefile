.PHONY: check lint typecheck test format

check: lint typecheck test

lint:
	ruff check .
	ruff format --check .

typecheck:
	mypy

test:
	pytest -q

format:
	ruff check --fix .
	ruff format .
