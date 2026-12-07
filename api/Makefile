.PHONY: check check-cadet lint typecheck test format migrate revision serve job-territory-base job-regime-data job-mysociety-ep

check: lint typecheck test check-cadet

check-cadet:
	cd cadet && PATH="$$PWD/.venv/bin:$$PATH" $(MAKE) check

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

migrate:
	alembic upgrade head

revision:
	alembic revision --autogenerate -m "$(m)"

serve:
	cadre serve

job-territory-base:
	python -m jobs.territory_base

job-regime-data:
	python -m jobs.regime_data

job-mysociety-ep:
	python -m jobs.mysociety_ep
