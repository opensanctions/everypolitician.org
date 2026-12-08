# cadre

A stand-alone API for politically exposed person (PEP) data, named for the cadres who
fill positions. It is meant to be the system of record for OpenSanctions' PEP data:
the territories, bodies and positions that make someone a PEP, the people who hold
them, and the regimes that say which positions count. everypolitician.org is to be its
public face, and the API may be served as `api.everypolitician.org`.

## Why

Sanctions data is close to solved: governments publish lists designed to be crawled.
PEP data is not. Whether someone is a PEP is inferred from the office they hold, and
office-holding is documented across thousands of fragmented sources. Incumbent
providers close the gap with large analyst teams.

cadre is built on a different bet: that many small automated processes, crawlers and
LLM loops among them, writing through one API, can add up to the same depth. That
comes with constraints: official sources, every fact attributable to where it came
from, and explicit statements of what is not covered.

- **Offices, not people.** The unit of work is the position. We track offices and who
  holds them, rather than collecting lists of names.
- **Regimes are the benchmark.** The EU AMLR, FATF and national rulebooks are mapped
  rule by rule onto position types and territories. That decides whether a position is
  exposed and under which clause, and it says which positions a regime expects in each
  territory, so coverage becomes measurable.
- **State across sources.** zavod, the OpenSanctions crawler framework, is a stateless
  flow from source to data product. PEP data needs what that flow lacks:
  cross-verification between sources, cheap one-off imports, and retention beyond the
  time a source publishes someone.

The background is in `docs/background.md`.

## How it works

**Many jobs, one set of integrity rules.** cadre acquires nothing itself. Every writer
is a *job*: a crawler, an LLM loop, a one-off script with a human in it. Jobs talk to
the API over HTTP and hold the rules of their own task; the API holds the integrity
rules and applies them on every write, so the data stays coherent whatever the jobs
send.

**The model** has a policy side and a data side:

- territories, regimes and their rules, body types and position types;
- bodies, positions, people, and tenures (one person holding one position for one term).

**Records, facts, merges.**

- *Records* are a resource's external IDs, a namespace and a key such as
  `wikidata`/`Q64`. Jobs look up and write resources by record key, so they never need
  to know cadre's own IDs.
- *Facts* hold descriptive and multi-valued data (names in other languages,
  identifiers, source URLs), each value with its own lineage and quality rank, in the
  style of the FollowTheMoney statement model. Columns hold only what the rules query
  on.
- *Merging* reflects resolution decisions a job has made; cadre does not run an entity
  resolution pipeline of its own. Tenures are the exception: they are folded by
  structure, by their ends and dates, at write time.

**Planned on top:** *exposure* derives which rules apply to a position, tenure or
person, and how long the data is kept, from position types, territories and regime
rules; it is never stored as a flag. *Reconcile* answers "do you know X?" with ranked
candidates and leaves the decision to the job. An *export* feeds zavod, which publishes
the OpenSanctions PEP datasets.

## Status

Early and moving fast. Built: territories, regimes and rules, body and position types,
bodies, positions, people, tenures, facts and records, merging, accounts and roles.
Jobs: `territory_base` (rigour's territory set), `regime_data` (the YAML in
`data/`) and `mysociety_ep` (EveryPolitician's legislators, read from GitHub).
Reconcile ranks candidates of one type against names, territories and neighbours.
Not yet built: exposure, the export, the admin UI, split and the audit log. The build
order is in `docs/roadmap.md`.

## Running it

Python 3.13+, a local Postgres and uv:

    createdb cadre
    uv sync
    make migrate
    make serve

The API is under `http://localhost:8000/api/1`, its interactive docs at `/docs`.
Reads are open; writes need an account. Jobs run as a job account and send its secret,
which is shown once:

    cadre account create --kind job --name territory-base --role policy-editor
    export CADRE_API_TOKEN=cadre_...
    export CADRE_API_URL=http://localhost:8000
    make job-territory-base
    make job-regime-data

A `data-editor` account runs the data jobs; `make job-mysociety-ep` loads every
legislature, `python -m jobs.mysociety_ep DE AD` only the countries named.

Settings come from `CADRE_*` environment variables, among them `CADRE_DATABASE_URL`
for the server and `CADRE_API_URL` for jobs, which defaults to the public server.

Jobs talk to the API through `cadet`, the client library in `cadet/`.

## Development

With the `.venv` activated, `make check` runs ruff, mypy strict and pytest, then the
same for `cadet/`, which has its own `.venv` (`cd cadet && uv sync`). Tests need a
Postgres database named `cadre_test` on localhost, or `CADRE_DATABASE_URL` pointing
elsewhere.

The code is layered: `cadre/api` (routers) calls `cadre/logic` (plain functions, where
the integrity rules live) over `cadre/model` (SQLAlchemy Core tables), with
`cadre/shapes` for the pydantic wire models. Jobs live in `jobs/` and use only the API,
through the `cadet` client.

## Documents

The design is written down in `docs/`, each document listing what is decided and what
is still open:

- `background.md`: why the application exists and where it sits
- `spec.md`: what the API does and the principles it follows
- `model.md`: the domain model, resource by resource
- `identity.md`, `facts.md`, `tenures.md`: records and merging, facts, tenure identity
- `exposure.md`: the logic still to build; `reconcile.md`: the candidate lookup
- `logic.md`, `api.md`, `security.md`, `stack.md`, `ui.md`: how it is built
- `jobs.md`, `roadmap.md`: the jobs that write to it, and the build order

`data/` holds the reference data the first jobs load: `types.yml` for body and position
types, `regimes/` for regimes and their rules.
