# EveryPolitician

A database of political office-holders. This is a monorepo:

- `api/`: cadre, the API that owns the data (Python, FastAPI, Postgres). Rules for
  working in it are in `api/AGENTS.md`.
- `site/`: everypolitician.org, public pages and `/admin` (Next.js). Rules in
  `site/AGENTS.md`.
- `cadet/`: the Python client for cadre's API.
- `jobs/`: the programs that write data into cadre; `jobs/data/` holds the reference
  data they load.

## Boundaries

- cadre owns the data and its integrity rules. The site and the jobs are clients of its
  HTTP API and never read or write its database.
- Jobs reach the API through cadet. A rule that keeps the data coherent belongs in
  cadre, not in a job.

## Documents

- cadre's design documents are in `api/docs/`, written to the conventions in
  `api/AGENTS.md`.
- `plans/` is local and gitignored: transitional context for a change in progress. No
  code, doc, commit message or PR refers to it.

## Checks

Each project has its own gate: `make check` in `api/` (cadre, then cadet) and in
`jobs/`; `npm run check-styles` and `npm run test:run` in `site/`.
