---
description: What the PEP data API does, the domain rules it enforces, and the questions still open.
date: 2026-12-12
tags: [spec, api, domain-model, facts, merging, tenures, zavod, positions]
---

# Spec

## Scope

The application does one thing: an API, done well. It does not acquire data, crawl
sources or run extraction. It is an inert verification layer, not a data processing
stack.

## Principle: many jobs, one set of integrity rules

The API sits between an army of small data acquisition and cleanup programs, called
jobs, and one coherent domain model. Jobs are many, narrow and replaceable: zavod
crawlers, LLM loops, one-off scripts with a human in them. Each job holds the business
rules of its own task, such as how to find state-owned enterprises in Wikidata. None
can override the data integrity rules encoded in the API, which applies them on every
write so the core dataset stays coherent whatever the jobs send.

"Job" is the generic term for every writer; accounts, for example, are made per job.
Examples of job types are in `jobs.md`.

## API

- REST, with deep validation of business rules on write.
- One standardized way to pass facts for the main resources.
- Lookup and writes by record key: a namespace such as `wikidata` or a zavod dataset,
  and the ID in it. See `identity.md`.
- Reconciliation: a job describes what it has and gets ranked candidates across all
  resources. A key component, specified in `reconcile.md`.

## Facts

Descriptive and multi-valued data are facts: per-value statements with lineage and a
quality rank, written inline with the resource. Known-false facts are kept so they are not
reinstated. Columns are picked from facts under the lineage rules. Specified in
`facts.md`.

The domain model is tight. No column exists in anticipation of a need.

## Merging and identity

People, positions, bodies and territories can be merged, never across types, and a
position never with its successor. The application does not build an entity resolution
pipeline. It only needs a model that reflects resolution decisions made by a job. Building
a new resolver here would be a failure. Merging, its reversal, external identifiers and
the application's own IDs are specified in `identity.md`.

## Tenures and succession

- One tenure per term, identified by its ends and dates and folded at write time.
  Specified in `tenures.md`.
- Precisely dated tenures refine less precisely dated positions.
- Tenures and position or body succession are rule-driven models. They need no lookups.
- Wikidata relations beyond P39 become tenures too, for example SOE management.

## Reference data

- Territories start with the rigour territory set. Lower tiers are backfilled from
  Wikidata and GeoNames. Not every territory has a code.

## Export

One person-centric stream of FollowTheMoney statements: persons, their occupancies and
the positions those name, with regimes and rules carried as codes. Specified in
`export.md`.

## zavod

zavod relies on cadre for position classification and exposure. Today zavod holds a
`position` table: crawlers call `categorise()` at crawl time and drop a position unless
it is marked as PEP, the Wikidata shed and the `ann_pep_positions` analyzer read the same
table, and humans edit the PEP flag and the scope and role topics on the positions page
of the zavod UI.

- Position classification becomes position alignment. Each position is aligned to a
  position type, and the PEP flag and topics zavod stores today are derived from it
  (`exposure.md`). zavod's stored position decisions are not imported.
- The stored decision vocabulary stays the FollowTheMoney topics customers filter on,
  which the export derives from position types.
- Crawlers reach cadre through a framework that combines cadet with zavod's position
  helpers (`zavod/stateful/positions.py`) and retires them.
- zavod's positions page, then its `position` table, retire once the Wikidata shed and
  the analyzer read from cadre's output.

## Open

Domain

- Can tenures overlap?
- Can a position link to more than one body?

zavod

- Whether zavod reads classifications from a snapshot synced at a cadence, or looks them
  up live.
- How positions a crawler sees for the first time reach cadre: written by the crawler
  through the framework, or pulled from zavod by a job.
- Whether positions are seeded from zavod's table at all.
- The framework's shape: what it keeps from cadet and from the position helpers, and
  where it lives.
