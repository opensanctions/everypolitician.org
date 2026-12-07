---
description: Technology and architecture decisions for the PEP data API, and the ones still open.
date: 2026-12-06
tags: [stack, python, fastapi, postgres, auth, config, architecture]
---

# Stack

## Decided

- **Name.** cadre, the cadres who fill positions; kadry in Russian, Kader in German.
  Distribution name `opensanctions-cadre` if ever published, since `cadre` is taken on
  PyPI. The `ep` in exported IDs and the keyless namespace stands for everypolitician.
- **Python 3.13 or newer, async.** FastAPI for the HTTP layer, following FastAPI's own
  current best practices rather than any existing OpenSanctions app, SQLAlchemy for the
  database, pytest for tests in a flat top-level `tests/`. One `exc.py` holds the
  application's exceptions.
- **Dependencies.** followthemoney for the entity model and rigour for identifiers,
  territories and environment helpers. nomenklatura is uncertain. The FollowTheMoney
  packages are pinned exactly; no `uv.lock` is checked in.
- **Postgres.** One database. Schema changes go through Alembic. Tests run against a
  real Postgres, never SQLite. Reconciliation is likely to run on Postgres full-text
  search; see `reconcile.md`.
- **Configuration.** Twelve-factor, on the yente pattern: one flat settings module
  whose constants are each read once at import from the environment through rigour's
  helpers, with a `CADRE_` prefix, defaults inline, and a deprecation shim when a
  variable is renamed.
- **Authentication.** A simple API key system. One way to obtain a key is to hit an
  IAP-authenticated endpoint. Tools mint job-specific keys. Keys carry read and write
  scopes.
- **Logging.** The zavod and yente setup: structlog, JSON to stdout in production, a
  console renderer in development, context variables merged into every line. Error
  tracking and metrics come later.
- **Job-facing documentation.** Many jobs will be written by AI, so documentation for
  job authors is essential: the OpenAPI document FastAPI produces, and guides beyond
  it. The guides live in this repo and are published as a site that the API links to.
- **Tooling.** A uv-managed project with a local `.venv`. Ruff with factory defaults
  and no rule configuration, mypy in strict mode. `make check` is the one code gate:
  ruff check, ruff format check, mypy, pytest. No pre-commit hooks.
- **Docker and CI.** A two-stage Dockerfile on the yente pattern, `python:3.13-slim`
  and a non-root `app` user. GitHub Actions for CI.
- **Rolling releases.** Production software, unversioned: no version bumps or tags.
- **Layout.** Layers, not resource slices: `api` (routers) → `logic` (functions on a
  session, where the integrity rules live) → `model` (SQLAlchemy ORM), with `shapes`
  for the pydantic wire models, since "schema" is FollowTheMoney's word. One module per
  resource in each package; cross-cutting resources such as records are logic modules
  the resource logic calls. Functions in modules, no service or repository classes.
- **Database access.** SQLAlchemy Core: tables on one metadata with a naming
  convention for constraints, and a typed pydantic row model per table that logic
  returns, built from `row._mapping`. No ORM: the async ORM does IO implicitly
  (autoflush, expiry, lazy loads), and an async session cannot. A connection per
  request from a yield dependency that only opens and closes; write routes commit
  explicitly, because FastAPI runs a dependency's exit code after the response is sent,
  and every write is one `insert` or `update` with `returning`. Every timestamp is set
  by the database, so the timestamps of one request share the transaction's `now()`.
  Alembic is configured in `pyproject.toml` with a stub `alembic.ini`, its environment
  is online only and takes an advisory lock; migrations are a separate step, never run
  at startup.
- **Errors.** Logic raises the exceptions in `exc.py`, never `HTTPException`. The app
  factory maps them, request validation and the framework's own HTTP errors to one body
  (`detail`, `errors`); validation is 400, not 422. Specified in `api.md`.
- **HTTP client.** httpx2, Pydantic's continuation of httpx, for tests and jobs.
- **Tests.** A real Postgres `cadre_test`, its schema built from the migrations once
  per session and its tables truncated after each test. httpx2 `AsyncClient` against
  the ASGI app, pytest-asyncio in strict mode on a session-scoped loop. One test checks
  that the migrations match the model. Tests and jobs are type-checked with the code,
  and `tests/` is grouped by layer: `api`, `logic`, `jobs`.
- **Client library.** `cadet/`, a standalone uv project in the repo: a synchronous
  httpx2 client with read methods for the policy resources and raw calls for the rest,
  which jobs use. It tracks the API as built, with no backward compatibility: strict
  read shapes, and a test in the main suite that fails when they drift from the
  OpenAPI document.
- **Jobs in the repo.** `jobs/<name>/` packages in the same uv project under a `jobs`
  dependency group, run as `python -m jobs.<name>`, talking to the API over HTTP with
  `CADRE_API_URL` and authenticating with the job secret in `CADRE_API_TOKEN`;
  never to the database.
- **Tooling, continued.** Dev and jobs dependencies as PEP 735 groups, uv default
  groups. Makefile: `check`, `lint`, `typecheck`, `test`, `format`, `migrate`,
  `revision`, `serve`, `job-<name>`. `.editorconfig`.
- **CI.** One GitHub Actions job with a Postgres service container running `make check`.
- **Streaming export.** Exports stream rather than materialise.
- **Audit log on everything.** Every change names the job and the user behind it.
- **Admin UI.** A static Next.js export from `ui/`, served by the application under
  `/admin` and using the API with a minted key. Specified in `ui.md`.

## Open

- Where it runs. The candidate host is `api.everypolitician.org`.
- How background work runs, if any. Work queues inside the application are a warning
  sign that it is drifting from an API into a data processing tool.
- Whether API keys also carry per-resource roles: can this key edit territories, read
  people, write tenures? Whether keys need to be stored hashed. Whether a key lives on
  the account or in a key table pointing at it.
- Whether the audit log must support restoring earlier states.
- yamllint for `data/`.
- The Dockerfile, with the UI's Node build stage, and an image to ghcr from CI.
- Compose targets for a local Postgres, if a plain local instance stops being enough.
- mkdocs-material for the job-facing guides, with the OpenAPI document linked.
