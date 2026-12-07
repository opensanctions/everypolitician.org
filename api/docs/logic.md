---
description: The logic layer — what it decides beyond storage, how its predicates are shared, and how policy computation is cached by a world version.
date: 2026-12-06
tags: [logic, picking, predicates, dates, territories, cache, world, reconcile, exposure]
---

# Logic

`cadre/logic/` is plain functions over SQLAlchemy Core, one module per resource. Much of
it is storage: finding the target of a write, checking references, saving columns,
attaching records and adding facts. This document covers the rest, the business logic:
what the application decides from the data it holds.

## Rules

What the layer decides

- Picking: the columns derived from a resource's facts.
- Upkeep of the reconcile index (`reconcile.md`).
- Date semantics: comparing partial dates, telling whether two tenures can describe one
  term, and picking a tenure's status.
- Territory semantics: whether X lies in Y, what level Y has, and what that means for
  merges and rules.
- Exposure: which rules of which regime apply to a position, a tenure or a person, and
  how long their data is kept (`exposure.md`).

Predicates

- These decisions are built from small predicates and helpers shared across the layer:
  date picking and comparison, territory relations, and higher-level resource helpers
  built on top of them.
- Names are the main design tool of the layer, and are chosen with great care. A
  function's name says exactly what it computes or refuses, in the domain's words, so
  that a rule reads as a sentence of calls: `territories_above`,
  `check_parent_not_below`, `check_chain_ends_in_rigour`. A generic helper whose name
  must stay vague to serve several resources is split into concrete ones instead, even
  at the cost of a few repeated lines.
- A predicate lives in the module of its resource (the rule that keeps rigour's
  territories from being merged away, in `logic/territory.py`), in `logic/dates.py` for
  partial dates, or in `logic/world.py` for computation over the policy side.
- Dates build on `rigour.dates`: `prefix_interval`, `ended_before` and `starts_after`
  compare partial dates as the intervals they describe, not as instants.
- Territories follow cadre's own `parent_id` chain and fall back to rigour's data and
  functions where cadre's table has no answer. `territories_intersect` shows the kind of
  richer semantics rigour has; it is an example, not a function cadre must use.
- Territories and bodies each keep their own hierarchy functions, since territories
  are policy data bound for the world cache and bodies are not. In both, a parent that
  is the resource itself or below it is refused on write, and a resource is never
  merged with one above it.
- Every territory's parent chain ends in a rigour territory, checked by a lookup in
  rigour: the root holds a `rigour` record that rigour knows. A write that breaks this
  is refused; merges and deletes cannot break it.
- The first users are the merge refusals: a territory or body merged with its ancestor,
  a position merged with its successor, tenures with contradicting dates. Two tenures'
  dates are compatible when, for each of start, end, term start and term end, both are
  missing or one is a prefix of the other.

Picking

- Each resource has one picking function: it computes the resource's picked columns
  from all its live facts. It is pure, reads no database, and runs in every write that
  adds or retires facts; a sweep can reuse it.
- Date columns are always picked.
- `label` is picked only when it is null.
- A tenure's `status` is picked: `unknown` is overwritten with `current` or `ended` when
  the dates allow it.

Policy and instances

- The policy side changes rarely and is not performance-critical: territories, regimes,
  rules, body and position types and the links between them. The instance side is
  high-volume: persons, bodies, positions and tenures.
- A `world` table holds a version number. The logic bumps it in the transaction of every
  policy write; there is no trigger.
- Logic over policy data is cached with an awaited cache keyed on the world version, so
  that one policy write invalidates all of it and instance writes invalidate none.

Reconcile index

- The index is updated on write, perhaps in a FastAPI background task.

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
