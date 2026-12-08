---
description: Reconciliation, the candidate lookup across all resources — the index, the query, the endpoint, and the questions still open.
date: 2026-12-07
tags: [reconcile, lookup, postgres, fts, positions, people, territories, index, search]
---

# Reconcile

Reconciliation answers "do you know X?" for every resource: people, positions, bodies,
position types, body types and territories ("do you know Munich?"). Tenures are not
among them: their identity is structural, decided by their ends and dates
(`tenures.md`). A job describes what it has and gets back a ranked list of
candidates.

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
4. A search box in the UI, and "resources like this one" on a resource's page, the
   input of a manual merge in dedupe review.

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

## Rules

Index

- One table, `reconcile`, holds one row per live resource of every reconcilable type:
  the resource type and its address (the id, or the code for the reference
  resources), a weighted tsvector, the resource's own territory ids, the neighbours
  as `resource:id` strings, and when the row was indexed. A merged-away resource has
  no row.
- What goes in, by weight: the label, the `name` facts and the record keys at A,
  and for a type also its code, its examples and the labels of the positions or
  bodies aligned to it, which are examples in all but origin; every other name-type
  property of the resource's schema (`alias`, `weakAlias`, `previousName`,
  `abbreviation`) and a territory's code at B; a type's description at C; the labels
  of the neighbours at D. Identifier properties stay out: the record keys cover them.
- The neighbours: a person's positions, through its live tenures whatever their
  status; a position's body and type; a body's parent, type and positions; a
  territory's parent. Holders are not a position's neighbours: a position may have
  thousands. A type has none: what is aligned to it enters as examples, and only the
  sweep brings a new alignment to the type's row.
- A person's territories are those of the positions it holds. A position's and a
  body's is its `territory_id`; a territory's is itself; a type has none.
- Text is folded before it reaches Postgres, the same way on both sides: rigour's
  casefold and name sweep (punctuation out, dots and underscores as separators), then
  ASCII, then lower-case tokens. Postgres sees only those tokens, under the `simple`
  configuration. Deprecated facts are not indexed, as they are not picked.
- The index may lag. A write refreshes the row of the resource it writes, inside its
  transaction; a tenure write refreshes the persons it names before and after; a
  merge drops the loser's row and refreshes the survivor's; a delete drops the row;
  retiring facts refreshes the resource. Neighbours are left for `cadre reprocess`,
  which refreshes every row that is missing, or older than its resource, or older
  than a neighbour, in batches by key.

Query

- A query is for one resource type: `POST /<resources>/_reconcile`, with `names`,
  `match`, `territory`, `territory_scope`, `adjacent`, `like`, `limit` and `offset`.
  The reference resources take `names`, `match`, `like` (a code), `limit`, `offset`.
- Every name is folded into terms, every term is a prefix. `match: any` (the
  default) combines them by OR and ranks rows matching more of them higher; `match:
  all` requires every term. A query with no terms and no `like` is refused (400 on
  `names`).
- `territory` is a hard filter when given: the query territories are expanded at
  query time, to everything below them (`territory_scope: below`, the default) or
  along the whole chain, above as well (`chain`), and a row passes when its
  territories overlap the expansion. A row without territories passes every filter:
  the types have none, and a person without tenures would otherwise be invisible and
  get duplicated. The expansion lives at query time so the scope can be chosen per
  call.
- `adjacent` names neighbours as `resource:id` strings, such as `position:12` or
  `position_type:government.head`, validated against the resource names. A row that
  shares one of them ranks twice as high. The strings are used as given: a job that
  holds an external ID resolves it through the record lookup first.
- `like` builds the query from an existing resource: its own name and key tokens and
  its neighbours are added to the query's, and the resource itself is left out. An
  unknown record or code is 404 on `like`.
- The rank is Postgres' `ts_rank_cd` under the default weights, times the adjacency
  boost. Results come in rank order, ties by key, as a page with `total`, each hit
  the resource's list shape plus `score`.
- Reconcile is a read: anyone who may read the resource may query it.

Territory use cases the rules rest on

- A position from a state source. The Bavarian Landtag crawler queries positions with
  Bavaria. `below` returns Bavarian and municipal positions; `chain` adds the
  national ones, since a Bundestag seat is a German position.
- A person on import. The Lithuanian SOE crawler queries persons with Lithuania and
  the positions it already reconciled as `adjacent`. A person's territories come from
  those positions.
- A job that does not trust its country data, a Wikidata walk, gives no territory.

## Open

- Weights, the adjacency boost and the ranking as a whole are untuned. Recall and
  precision against a labelled set are to be measured before anything is tuned.
- Whether a re-ranking stage in Python, with holder counts and date fit as peploop
  has, is needed once the SQL pool is measured.
- Per-language text configurations, if folding to ASCII loses too much for some
  scripts.
- The sweep's cost at scale: finding stale persons runs correlated subqueries over
  every person. A watermark design, reindexing the holders of positions changed since
  the last run, is the next step if it shows.
- Whether deprecated names should stay searchable: a name a source got wrong is still
  a name a source might send again.
- Holders as a position's neighbours, for queries that know who holds the position.
- The dedupe review screen in the UI, which `like` serves.
