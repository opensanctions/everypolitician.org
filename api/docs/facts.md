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

      POST /api/1/persons/r/wikidata/Q7747
      {
        "label": "X",
        "facts": {
          "<prop>": [{"value": "...", "rank": "primary", "source_url": "..."}]
        }
      }

  The block is additive: it adds to what is known, it does not replace it.
- `rank` is the quality axis: primary (a government page), secondary (Wikipedia, the
  press), unsourced, deprecated.
- A fact is identified by resource type, namespace, key, property, value, lang, source
  URL and author. Facts carry `first_seen_at` and `last_seen_at`; writing a fact that
  exists bumps `last_seen_at` and changes nothing else. Facts are never updated
  otherwise: a replacement retires the old row and inserts a new one.
- Known-false facts are kept with rank deprecated, so a wrong date of birth or an outdated
  QID is not reinstated when a job finds it again.
- The author of a fact is an account, which is a user or a job.
- The export turns facts into statements of one dataset, `everypolitician`.

## Backfilling columns from facts

Lineage lives on the facts. A picking process derives the operational columns from them
under the lineage rules, so that deprecated or false facts are never picked, and the
columns stay simple for logic to query on. A missing `label` is picked from name and alias
facts with rigour's name picking; a position's inception and dissolution columns come
from its `inceptionDate` and `dissolutionDate` facts.

## Open

Scope and vocabulary

- body_type and position_type: do they need names of their own at all, given most
  reconcile material for a type is the names of the positions already aligned to it? If
  they do, an alias array column rather than facts?
- Territory properties, with no FtM schema: a fixed list in code (name, alias, weakAlias,
  altCode), or anything a job sends?
- Body validation: "Organization plus Company properties" as the rule, or any FtM property
  accepted on a body?

Backfill and columns

- When picking runs: on every write to the resource, on read, or as a sweep.
- If a job sets `label` explicitly, does it override the picked label, or is the
  explicit value just another name fact with primary rank?
- Which columns are picked and which are job-set only. Candidates: label on all five
  resources, position inception and dissolution, tenure dates.
- Does picking honour rank beyond excluding deprecated (primary beats secondary beats
  unsourced), or only exclusion?

Write semantics

- The block is additive "in most cases": which cases are not? How does a job retire a
  fact: a DELETE on the fact, sending it with rank deprecated, or only humans retire?
- Can an author retire another author's fact?
- Cleaning: does the API clean values on write by FtM property type (dates, countries) and
  fill `original_value`, or do jobs send clean values?

Known-false

- When a job re-sends a deprecated value: dropped silently, dropped and reported in the
  response, or the write rejected?
- Is deprecation attached to (record, property, value) regardless of author, or to one
  fact row? The fact identity above suggests the former needs its own rule.

Author and origin

- With `account` as author, does `origin` survive as the job's internal mechanism (as in
  FtM), or go?

Export

- Are low-rank facts dropped from the export, or exported with their rank? Which rank is
  the cut.
