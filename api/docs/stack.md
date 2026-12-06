---
description: Technology and architecture decisions for the PEP data API, and the ones still open.
date: 2026-12-06
tags: [stack, python, fastapi, postgres, auth, config, architecture]
---

# Stack

## Decided

- **Python, async.** FastAPI for the HTTP layer, SQLAlchemy for the database,
  pytest for tests.
- **Dependencies.** followthemoney for the entity model and rigour for identifiers,
  territories and environment helpers. nomenklatura is uncertain.
- **Postgres.** One database. Schema changes go through Alembic. Tests run against a
  real Postgres, never SQLite. Reconciliation is likely to run on Postgres full-text
  search; see `reconcile.md`.
- **Configuration.** Twelve-factor, on the yente pattern: one flat settings module
  whose constants are each read once at import from the environment through rigour's
  helpers, with an `EPAPI_` prefix, defaults inline, and a deprecation shim when a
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
- **Tooling.** A uv-managed project with a local `.venv`, ruff and mypy in strict mode,
  Makefile entrypoints as in the other OpenSanctions repos.
- **Streaming export.** Exports stream rather than materialise.
- **Audit log on everything.** Every change names the job and the user behind it.
- **No UI for now.** The application is an API. A UI waits for actual use cases and is
  decided on that signal when it arrives.

## Open

- The name. `epapi` is the working name. Candidates: kadry (also cadre, kader), the
  cadres who fill positions; diwan (also dewan), the Ottoman council of state and
  originally a register of officials; apparat, the apparatus of state; hakim, Arabic
  for ruler or judge, and Borges' Masked Dyer, Hakim of Merv; gotha, after the
  Almanach de Gotha, the directory of the high and mighty.
- Where it runs.
- How background work runs, if any. Work queues inside the application are a warning
  sign that it is drifting from an API into a data processing tool.
- Whether API keys also carry per-resource roles: can this key edit territories, read
  people, write tenures? Whether keys need to be stored hashed. Whether a key lives on
  the account or in a key table pointing at it.
- A client library for the API, and in which shape.
- Whether the audit log must support restoring earlier states.
- When a UI comes: is it everypolitician.org itself, or a separate management site such
  as manage.everypolitician.org? Login would be through IAP either way.
