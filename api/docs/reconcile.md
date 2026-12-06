---
description: Reconciliation, the candidate lookup across all resources — what it is for, what it must index, and the questions still open.
date: 2026-12-06
tags: [reconcile, lookup, postgres, fts, positions, people, territories]
---

# Reconcile

Reconciliation answers "do you know X?" for every resource: people, positions, bodies,
position types, body types and territories ("do you know Munich?"). Tenures are not
among them: their identity is structural, decided by their ends and dates
(`tenures.md`). A job describes what it has and gets back a ranked list of
candidates. This is the most clever component of the application and the one that
most needs a coherent design.

It generates candidates. It does not decide. Deciding whether a candidate is the same
thing is a job's work, by rules, a model or a person. That is how the application can
refuse to build an entity resolution pipeline and still prevent duplicates: resolution
is a job that calls reconciliation.

The name is deliberate: nomenklatura has matchers, and the two may or may not
intersect.

## Use cases

1. A position stated in a source. Is there already such an entry? If there are
   candidates, a model decides whether one of them is the same position.
2. A new position. A ranked list of position types, as the input of the alignment job.
3. A person on import. Is this person already in the system? The importing job calls
   reconciliation before it creates anyone, to avoid a duplicate.

## Prior art

peploop reconciles office titles against Wikidata positions today, and its design is
the starting point:

- Postgres full-text search over a local positions table. The searchable text is a set
  of folded tokens, stored whole and cut to six-character prefixes, from labels and
  aliases in every language and from the items a position links to.
- SQL returns a pool of a few hundred rows. Python re-ranks them with holder counts,
  date fit against the tenure, and type tags.
- Country is a scoring scope, not a filter. Filtering on it cost a quarter of recall.
- A shortlist of fifteen goes to a model, which picks from that closed set and returns
  a typed verdict. A rule gate vetoes anything picked from outside the shortlist.

nomenklatura offers only a DuckDB blocking index and nothing on Postgres, so there is
nothing to reuse directly.

## Candidate design

One possible design, not yet decided, puts most of the work into Postgres full-text
search:

- Per resource, a super-rich set of names and aliases, plus description texts.
- The many external identifiers a resource carries as records, such as Wikidata and
  GeoNames IDs. An identifier in the query is a strong hit.
- Hard filters on resource type, and on territory links, with some cleverness about the
  territory hierarchy.
- Adjacency as a signal. Names, identifiers and aliases of adjacent resources are
  indexed with the resource. A name query for a person that also carries the position
  ID of "Prime Minister of X" makes a person with a similar name and a link to that
  position a very strong candidate. A position type query where another country has a
  position of the same name linked to that type is good intel.
- Storage in its own table (resource type, resource ID, indexed text) with several
  full-text indexes, updated on every content write, perhaps in a FastAPI background
  task (`logic.md`). Each domain object might expose an `index_data()` method that yields its
  rows.

Recall and precision are tested and measured.

## Open

- Background task or inline indexing, within the update on write.
- `index_data()` on the domain objects, or a separate indexer per resource.
- How the territory hierarchy enters the filter.
- Ranking: full-text rank alone, or combined with adjacency and territory boosts.
