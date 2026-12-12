.PHONY: check check-cadet lint typecheck test format migrate revision serve

check: lint typecheck test check-cadet

check-cadet:
	cd ../cadet && PATH="$$PWD/.venv/bin:$$PATH" $(MAKE) check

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

