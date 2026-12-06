---
description: The fact table — per-attribute statements about resources with lineage and quality metadata, the inline write format, and how columns are backfilled from facts.
date: 2026-12-06
tags: [facts, statements, lineage, followthemoney, api, export]
---

# Facts

A fact is one attribute value of one resource, attached to one of its records (a
namespace and key, see `identity.md`): resource type, namespace, key, a property, a value,
and lineage and quality metadata for that value alone. It is the FollowTheMoney
statement model at small scale. Multi-valued and descriptive data (names in other
languages, identifiers, source URLs) live as facts; logic queries columns.

## Prior art

The FollowTheMoney statement is a row with `entity_id` (the source's ID), `canonical_id`
(the deduplicated cluster's ID), `prop`, `value`, `lang`, `original_value` (the value
before cleaning), `dataset`, `origin` (the mechanism that produced it), `first_seen` and
`last_seen`. Entities are only assembled from statements at export time, grouped by
canonical ID, which is what makes merging and unmerging lazy and reversible. zavod and the
OpenSanctions database are built on this.

## Rules

- Resources with facts: territory, body, position, person, tenure. None on regime, rule,
  body type or position type.
- Properties are FollowTheMoney property names: person → Person, position → Position,
  tenure → Occupancy, body → Organization with Company properties allowed as well. Bodies
  are not exported, so their validation need not be strict. External identifiers are not
  facts but records.
- Writes address a record and carry facts inline; the API expands them into rows on that
  record:

      PATCH /api/1/persons/r/wikidata/Q7747
      {
        "label": "X",
        "facts": {
          "<prop>": [{"value": "...", "rank": "primary", "source_url": "..."}]
        }
      }

  The block is additive: it adds to what is known and never retires a fact. Removing a
  fact is a separate call on the fact routes (a `DELETE` on one fact, or on all facts
  of a record), never a side effect of a resource write.
- Inline facts attach to the record the path addresses, never to the `same_as` records.
- Fact routes: `GET` and `DELETE` on `/<resource>/r/{namespace}/{key}/facts` read and
  retire the fact set of one record; `DELETE /facts/{id}` retires one fact, and a bulk
  call retires a list of IDs. Retiring sets `deleted_at` and keeps the row.
- A job drops the values its source no longer has by diffing: it writes its facts, reads
  the facts in the response, and retires the ones it holds that it did not send. In the
  common case of an unchanged source nothing is retired.
- The API cleans each value by its FtM property type. `original_value` holds the value
  as sent unless the write gives one. A value that fails cleaning is 400 on its `loc`
  (`["body", "facts", "<prop>", 0]`) and the write is rejected whole.
- The response to a write carries all of the resource's facts, not only those written.
- Duplicates are accepted on write: the same value from two authors, or with two ranks,
  is two rows. Export and derivation sort them out.
- `rank` is the quality axis: primary (a government page), secondary (Wikipedia, the
  press), unsourced, deprecated.
- A fact is identified by resource type, namespace, key, property, value, lang, source
  URL and author. Facts carry `created_at` and `updated_at`; writing a fact that
  exists bumps `updated_at` and changes nothing else. Facts are never updated
  otherwise: a replacement retires the old row and inserts a new one.
- Known-false facts are kept with rank deprecated, so a wrong date of birth or an outdated
  QID is not reinstated when a job finds it again.
- The author of a fact is an account, which is a user or a job.
- `origin` stays on the fact as the mechanism that produced the value, as in zavod. Its
  vocabulary is specified with the zavod integration, not here, and is not an open
  question of this document.
- The export turns facts into statements of one dataset, `everypolitician`.

## Backfilling columns from facts

Lineage lives on the facts. A picking process derives the operational columns from them
under the lineage rules, so that deprecated or false facts are never picked, and the
columns stay simple for logic to query on. A missing `label` is picked from name and alias
facts with rigour's name picking; a position's inception and dissolution columns come
from its `inceptionDate` and `dissolutionDate` facts.

## Open

Fact routes

- The bulk retire: `POST /facts/_delete` with a list of IDs, or another spelling; and
  whether an unknown ID fails the batch or is skipped.
- The author (`created_by`) before there is authentication: none, an account named by a
  request header, or no fact writes until auth exists. A job's diff must cover only the
  facts it holds, so it needs the author, or `origin` standing in for it.

Scope and vocabulary

- body_type and position_type: do they need names of their own at all, given most
  reconcile material for a type is the names of the positions already aligned to it? If
  they do, an alias array column rather than facts?
- Territory properties, with no FtM schema: a fixed list in code (name, alias, weakAlias,
  altCode), or anything a job sends?
- Body validation: "Organization plus Company properties" as the rule, or any FtM property
  accepted on a body?

Fact state (deferred)

- How a fact is retired beyond `DELETE`, and whether one author may retire another's.
- Whether a re-sent value with another rank replaces the old fact.
- When a job re-sends a deprecated value: dropped silently, dropped and reported in the
  response, or the write rejected; and whether deprecation attaches to (record,
  property, value) regardless of author, or to one fact row.

Backfill and columns (deferred)

- When picking runs: on every write to the resource, on read, or as a sweep.
- If a job sets `label` explicitly, does it override the picked label, or is the
  explicit value just another name fact with primary rank? Whether `label` becomes
  optional on create when a name fact is given.
- Which columns are picked and which are job-set only. Candidates: label on all five
  resources, position inception and dissolution, tenure dates.
- Does picking honour rank beyond excluding deprecated (primary beats secondary beats
  unsourced), or only exclusion?

Export

- Are low-rank facts dropped from the export, or exported with their rank? Which rank is
  the cut.
