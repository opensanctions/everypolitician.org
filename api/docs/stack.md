---
description: Technology and architecture decisions for the PEP data API — what is built, what is decided but not built, and what is open.
date: 2026-12-12
tags: [stack, python, fastapi, postgres, auth, config, architecture, deployment]
---

# Stack

## Built

- **Name.** cadre, the cadres who fill positions; kadry in Russian, Kader in German.
  Distribution name `opensanctions-cadre`, since `cadre` is taken on PyPI. The `ep` in
  exported IDs and the keyless namespace stands for everypolitician.
- **Python 3.13 or newer, async.** FastAPI for the HTTP layer, SQLAlchemy Core for the
  database, pytest against a real Postgres. One `exc.py` holds the application's
  exceptions; logic raises them, never `HTTPException`, and the app factory maps them,
  request validation and the framework's own errors to one body (`api.md`); validation
  is 400, not 422.
- **Dependencies.** followthemoney for the entity model and rigour for identifiers,
  territories, dates and environment helpers, both pinned exactly; no `uv.lock` is
  checked in. nomenklatura is not used.
- **Layout.** Layers, not resource slices: `api` (routers) → `logic` (functions on a
  connection, where the integrity rules live) → `model` (Core tables and a typed row
  model per table), with `shapes` for the pydantic wire models, since "schema" is
  FollowTheMoney's word. One module per resource in each package; cross-cutting
  concerns are logic modules the resource logic calls. Functions in modules, no service
  or repository classes.
- **Database access.** No ORM: the async ORM does IO implicitly (autoflush, expiry, lazy
  loads), and an async session cannot. A connection per request from a yield
  dependency that only opens and closes; write routes commit explicitly, because
  FastAPI runs a dependency's exit code after the response is sent. Every timestamp is
  set by the database, so the timestamps of one request agree. Alembic migrations are a
  separate step under an advisory lock, never run at startup.
- **Configuration.** Twelve-factor, on the yente pattern: one flat `settings.py` whose
  constants are each read once from `CADRE_*` variables through rigour's helpers.
- **Authentication.** Accounts with roles, job secrets and IAP assertions, in
  `security.md`.
- **Audit log.** Every write route hands logic an operation, the caller and what the
  call did, and commits through it, which writes the call's audit event
  (`audit_log.md`).
- **Logging.** structlog with context variables merged into every line, JSON when
  `CADRE_LOG_JSON` is set, a console renderer otherwise.
- **Tests.** A real Postgres `cadre_test`, its schema built from the migrations once per
  session and truncated after each test; httpx2 against the ASGI app; one test checks
  that the migrations match the model. `tests/` is grouped by layer, `api` and `logic`,
  with the cross-cutting tests flat. Jobs are not tested.
- **Client library.** `cadet/`, a standalone uv project in the repo: a synchronous
  httpx2 client jobs use, tracking the API as built with no backward compatibility, and
  a test in the main suite that fails when its shapes drift from the OpenAPI document.
- **Jobs in the repo.** `jobs/` at the everypolitician repository root, a uv project of
  its own that depends on cadet; each job is a `jobs.<name>` package, run as
  `python -m jobs.<name>`, talking to the API over HTTP through cadet and never to the
  database.
- **Tooling.** A uv-managed project with a local `.venv`; ruff with factory defaults,
  mypy strict. `make check` is the one gate, for cadre and then cadet; the Makefile
  lists the rest. One GitHub Actions job with a Postgres service runs it.
- **Docker and CI image.** A two-stage Dockerfile on the yente pattern,
  `python:3.13-slim` and a non-root `app` user. CI pushes it to the everypolitician
  Artifact Registry as `test` from `develop` and `prod` from `main`, as it does the
  site's image.
- **Rolling releases.** Production software, unversioned: no version bumps or tags.
- **Deployments.** Defined in `operations/tf/everypolitician` beside the sites, on
  Cloud Run behind the EP load balancer. cadre-test serves
  `api.test.everypolitician.org` and accepts IAP assertions from the test site. Both
  deployments share one Cloud SQL Postgres instance, `everypolitician`, with a
  database and user each (`cadre_test`, `cadre_prod`); it takes connections only
  through Cloud SQL connectors, so reaching it needs IAM access to the instance as
  well as the password. Access to the API is cadre's own auth, not network
  placement, so jobs can run anywhere and choose their target.
- **Migrations and reprocessing.** CI runs `alembic upgrade head` as a Cloud Run job
  before deploying a new image, so migrations land on test first. `cadre reprocess`
  is a Cloud Run job a scheduler starts hourly.

## Decided, not built

- **cadre-prod.** At `api.everypolitician.org`, deployed from `main` like cadre-test
  is from `develop`, accepting IAP assertions from the prod site's `/admin` backend.
- **Streaming export.** Exports stream rather than materialise.
- **Admin UI.** Pages under `/admin` of the everypolitician.org Next.js site in
  `site/`, with stylesheets of their own, behind Google IAP, calling this API as the
  signed-in user (`ui.md`).
- **Job-facing documentation.** Many jobs will be written by AI, so guides beyond the
  OpenAPI document live in this repo and are published as a site the API links to.

## Open

- How background work beyond reprocessing runs, if any. Work queues inside the
  application are a warning sign that it is drifting from an API into a data
  processing tool.
- yamllint for `jobs/data/`.
- Compose targets for a local Postgres, if a plain local instance stops being enough.
- mkdocs-material for the job-facing guides, with the OpenAPI document linked.
