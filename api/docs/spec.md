---
description: What the PEP data API does, the domain rules it enforces, and the questions still open.
date: 2026-12-06
tags: [spec, api, domain-model, facts, merging, tenures]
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

"Job" is the generic term for every writer; API keys, for example, would be issued per
job. Examples of job types are in `jobs.md`.

## API

- REST, with deep validation of business rules on write.
- One standardized way to pass facts for the main resources.
- Lookup by Wikidata QID and by OpenSanctions dataset IDs.
- Reconciliation: a job describes what it has and gets ranked candidates across all
  resources. A key component, specified in `reconcile.md`.

## Facts

- Facts carry trust and sourcing metadata.
- A fact can be known to be false: a wrong date of birth, a merged or outdated QID. Known
  false facts are kept so they are not reinstated.
- The domain model is tight. No column exists in anticipation of a need.

## Merging

- People, positions and bodies (state-owned enterprises, government units) can be
  merged.
- Positions merge only within a hierarchy. A position is never merged with its
  successor.
- The application does not build an entity resolution pipeline. It only needs a model
  that reflects resolution decisions made by a job. Building a new resolver here would
  be a failure.

## Tenures and succession

- Precisely dated tenures refine less precisely dated positions.
- Tenures and position or body succession are rule-driven models. They need no lookups.
- Wikidata relations beyond P39 become tenures too, for example SOE management.

## Reference data

- Territories start with the rigour territory set. Lower tiers are backfilled from
  Wikidata and GeoNames. Not every territory has a code.
- Regimes and rules are part of the exported data.

## Export

Tenures and their adjacent entities. Low-trust fact values may be skipped. zavod reads
from this export, possibly as a dataset dump to a bucket at a fixed cadence.

## Open

- Can tenures overlap?
- Can a merged person keep diverging facts, such as date of birth, death or gender?
- Can a position link to more than one body?
- Undoing merges: are facts audit-logged individually or as nested entities? Do merges
  get their own log? Do facts actually merge, or stay attached to their original record?
  Could the nomenklatura resolver model be reused?
- Does zavod write to the API? Does it look positions up there live?
