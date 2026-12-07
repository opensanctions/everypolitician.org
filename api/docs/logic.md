---
description: The logic layer — the principles it follows and the functionality it still has to build.
date: 2026-12-07
tags: [logic, principles, naming, picking, predicates, cache, world, reconcile, exposure]
---

# Logic

The logic layer is where cadre decides things from the data it holds. This document
states the principles the layer follows and lists what it still has to build; what is
built is recorded in the code.

## Principles

- Logic is plain functions over SQLAlchemy Core: one module per resource, plus
  `logic/dates.py` for partial dates and `logic/world.py` for computation over the
  policy side. There are no service classes.
- Naming is the main design tool. A function's name says exactly what it computes or
  refuses, in the domain's words, so that a rule reads as a sentence of calls. A helper
  whose name must stay vague to serve several resources is split into concrete ones,
  even at the cost of a few repeated lines: `territories_above(id)`, not
  `ancestors(table, id)`.
- Decisions are built from small predicates the rest of the layer reuses: date
  comparisons, territory relations, and resource helpers on top of them.
- A predicate is pure where it can be, reading no database, so it can be tested and
  cached without one.
- A resource's picked columns follow from its live facts: its picking function runs in
  every write and every retire that touches them, and is passed in or called by name,
  never looked up.
- What changes with the clock alone, such as a tenure's status once its end date
  passes, or that a write leaves for later, such as the duplicate tenures a person
  merge produces, is brought up to date by `cadre reprocess`, which calls each such
  task by name.
- The policy side changes rarely and is not performance-critical: territories, regimes,
  rules, body and position types and the links between them. Computation over it may be
  cached. The instance side is high-volume: persons, bodies, positions and tenures. It is
  never cached.
- Logic builds on rigour. `rigour.dates` compares partial dates as the intervals they
  describe. Territories use cadre's own table first and fall back to rigour's data and
  functions; `territories_intersect` shows the kind of richer semantics on offer.

## To build

Picking

- A picking function for territories, whose label is still required on every create.

World version

- A `world` table holds a version number. The logic bumps it in the transaction of every
  policy write; there is no trigger.
- Computation over the policy side is cached with an awaited cache keyed on the world
  version, so one policy write invalidates all of it and instance writes invalidate
  none.

Reconcile index

- The index is updated on write, perhaps in a FastAPI background task (`reconcile.md`).

Tenures

- Folding in the merge: a person or position merge leaves the duplicate tenures it
  produces for the `reprocess` sweep. The merge could fold them itself, grouping the
  survivor's live tenures by their other end and applying the pair rule of
  `tenures.md`, so the merge route and `same_as` writes fold at once and the sweep
  stays the catch-all. Timing only; a wrong merge a human later splits leaves the
  folded tenures merged either way.

Exposure

- The five exposure questions (`exposure.md`).

## Open

Cache

- The awaited cache: a small decorator in `logic/world.py` that reads the version and
  keys on (version, arguments), or a library such as `async-lru` with the version passed
  as an argument.
- How much policy data one process holds once finer territories from GeoNames arrive,
  and whether a territory edit should invalidate everything.

Territories

- Which rigour data cadre draws on beyond codes, such as contested claims.

Reconcile index

- A background task runs after the response and loses its work if it fails: acceptable,
  or does the update belong in the write transaction?
