# cadre

A stand-alone API for politically exposed person (PEP) data, named for the cadres who
fill positions. It is the system of record for EveryPolitician's PEP data: the
territories, bodies and positions that make someone a PEP, the people who hold them, and
the regimes that say which positions count. everypolitician.org is its public face;
OpenSanctions consumes its export as the `everypolitician` dataset, and zavod relies on
it for position classification and exposure.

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
  resolution pipeline of its own.

**On top:** *exposure* derives which rules apply to a position, tenure or person, and
how long the data is kept, from position types, territories and regime rules; it is
never stored as a flag. *Removal* slims a person no longer retained, after a grace
period, and lets an admin restrict or suppress one. *Reconcile* answers "do you know X?" with
ranked candidates and leaves the decision to the job. The *export* is a statement CSV
that zavod reads as the OpenSanctions `everypolitician` dataset.

## Status

Early and moving fast. All of the above is built, the export and the audit log
included, and so is sign-in through IAP; split and the admin UI are not. Jobs: `territory_base`
(rigour's territory set), `regime_data` (the YAML in `../jobs/data/`) and `mysociety_ep`
(EveryPolitician's legislators).

## Running it

Python 3.13+, a local Postgres and uv:

    createdb cadre
    uv sync
    make migrate
    make serve

The API is under `http://localhost:8000/api/1`, its interactive docs at `/docs`.
Every call needs an account. Jobs run as a job account and send its secret, which is
shown once; a job that reads holds `data-viewer` next to its editor role:

    cadre account create --kind job --name territory-base \
        --role policy-editor --role data-viewer
    export CADRE_API_TOKEN=cadre_...
    export CADRE_API_URL=http://localhost:8000
    cd ../jobs
    make territory-base
    make regime-data

A data job's account holds `data-editor` and `data-viewer`; `make mysociety-ep` loads every
legislature, `python -m jobs.mysociety_ep DE AD` only the countries named.

Settings come from `CADRE_*` environment variables, such as `CADRE_DATABASE_URL`.

## Development

With the `.venv` activated, `make check` runs ruff, mypy strict and pytest, then the
same for `../cadet/`, which has its own `.venv` (`cd ../cadet && uv sync`). Tests need a
Postgres database named `cadre_test` on localhost, or `CADRE_DATABASE_URL` pointing
elsewhere.

The code is layered: `cadre/api` (routers) calls `cadre/logic` (plain functions, where
the integrity rules live) over `cadre/model` (SQLAlchemy Core tables), with
`cadre/shapes` for the pydantic wire models. Jobs live in `../jobs/`, a project of
their own, and use only the API, through the `cadet` client in `../cadet/`.

## Documents

The design is written down in `docs/`, each document listing what is decided and what
is still open:

- why and what: `background.md`, `spec.md`
- the model: `model.md`, `identity.md`, `facts.md`, `tenures.md`
- on top: `exposure.md`, `removal.md`, `reconcile.md`
- how it is built: `logic.md`, `api.md`, `security.md`, `stack.md`, `ui.md`, `jobs.md`

`../jobs/data/` holds the reference data the first jobs load: `types.yml` for body and position
types, `regimes/` for regimes and their rules.
