# cadre

An API for politically exposed person data, named for the cadres who fill positions.
Jobs write positions, bodies, people and tenures through it; the API enforces the
integrity rules. The concept documents are in `docs/`, the reference data in `data/`.

    createdb cadre
    uv sync
    make migrate
    make serve
    make job-territory-base

With the `.venv` activated, `make check` runs ruff, mypy strict and pytest. Tests need a Postgres database named
`cadre_test` on localhost, or `CADRE_DATABASE_URL` pointing elsewhere.
