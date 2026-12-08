---
description: The logic layer — the principles it follows and the functionality it still has to build.
date: 2026-12-08
tags: [logic, principles, naming, picking, predicates, cache, world, reconcile, exposure]
---

# Logic

The logic layer is where cadre decides things from the data it holds. This document
states the principles the layer follows and lists what it still has to build; what is
built is recorded in the code.

## Principles

- Logic is plain functions over SQLAlchemy Core: one module per resource, `dates.py`
  for partial dates, `text.py` for names, and the cross-cutting modules the resource
  modules call: `record`, `fact`, `merge`, `retire`, `reprocess`, `reconcile`, and
  `coded` for the code-addressed resources. There are no service classes.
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
- Derived facts run the other way: data cadre holds produces facts of rank `derived`,
  replaced in the write that changes it (`facts.md`). Today a position's `country`
  and `subnationalArea` follow its territory column.
- What changes with the clock alone, such as a tenure's status once its end date
  passes, that a write leaves for later, such as the duplicate tenures a person merge
  produces or the positions below a territory that becomes historical, or that a
  column added later needs filled, is brought up to date by `cadre reprocess`, which
  calls each such task by name.
- The policy side changes rarely and is not performance-critical: territories, regimes,
  rules, body and position types and the links between them. A `world` row holds a
  version that every policy write bumps in its own transaction, and `cached_by_world`
  in `logic/world.py` memoises a predicate's answers per (version, arguments). The
  cache holds answers, never table contents: memory follows what was asked, and a
  territory import, the most frequent policy write, throws answers away rather than
  reloading tens of thousands of rows. A check inside a policy write stays uncached,
  since it runs before the write's bump. The instance side is high-volume: persons,
  bodies, positions and tenures. It is never cached.
- Logic builds on rigour. `rigour.dates` compares partial dates as the intervals they
  describe. Territories use cadre's own table first and fall back to rigour's data.
- The reconcile index is derived state like the picked columns: a write refreshes the
  row of the resource it writes, by an explicit call beside the pick, and `cadre
  reprocess` refreshes the rows a neighbour's change leaves behind (`reconcile.md`).

## To build

Picking

- A picking function for territories, whose label is still required on every create.

Tenures

- Folding in the merge: a person or position merge leaves the duplicate tenures it
  produces for the `reprocess` sweep. The merge could fold them itself, grouping the
  survivor's live tenures by their other end and applying the pair rule of
  `tenures.md`, so the merge route and `same_as` writes fold at once and the sweep
  stays the catch-all. Timing only; a wrong merge a human later splits leaves the
  folded tenures merged either way.

Exposure

- The exposure questions after the first (`exposure.md`).

## Open

Cache

- A generation of cached answers is unbounded; whether to cap it once the distinct
  (type, territory) pairs are counted.

Territories

- Which rigour data cadre draws on beyond codes, such as contested claims.

