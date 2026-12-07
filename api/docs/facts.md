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
  tenure → Occupancy, territory → Territory (mostly names and aliases), body →
  Organization with Company properties allowed as well. Bodies are not exported, so
  their validation need not be strict. External identifiers are not facts but records.
- Writes address a record and carry facts inline; the API expands them into rows on that
  record:

      PATCH /api/1/persons/r/wikidata/Q7747
      {
        "label": "X",
        "facts": {
          "<prop>": [{"value": "...", "rank": "authority", "source_url": "..."}]
        }
      }

  The block is additive: it adds to what is known and never retires a fact. Removing a
  fact is a separate call on the fact routes (a `DELETE` on one fact, or on all facts
  of a record), never a side effect of a resource write.
- Inline facts attach to the record the path addresses, never to the `same_as` records.
- Fact routes: `GET` and `DELETE` on `/<resource>/r/{namespace}/{key}/facts` read and
  retire the fact set of one record; `DELETE /facts/{id}` retires one fact, and
  `POST /facts/_delete` with a list of IDs retires them all, failing the whole batch on
  an unknown ID. Retiring sets `deleted_at` and keeps the row.
- A job drops the values its source no longer has by diffing: it writes its facts, reads
  the facts in the response, and retires the ones it did not send. Which facts the diff
  covers is the job's rule: `territory_base` treats rigour as the truth for territory
  names, so it retires any `name`, `alias` or `weakAlias` rigour lacks, whoever wrote
  it. In the common case of an unchanged source nothing is retired.
- The API cleans each value by its FtM property type. `original_value` holds the value
  as sent unless the write gives one, and is null when it equals the cleaned value. A
  value that fails cleaning is 400 on its `loc` (`["body", "facts", "<prop>", 0]`) and
  the write is rejected whole.
- The response to a write carries all of the resource's facts, not only those written.
- Duplicates are accepted on write: the same value from two authors, or with two ranks,
  is two rows. Export and derivation sort them out.
- `rank` names the kind of source, plus one verdict:
  - `authority`: published by the body responsible for the fact (a government or
    parliament page, an official gazette, a register, a court record);
  - `media`: journalism (newspapers, broadcasters, news agencies);
  - `web`: other websites, Wikipedia and Wikidata included;
  - `research`: compiled datasets and studies, curated reference data such as rigour
    included;
  - `unsourced`: no source vouches for the value; the default when a write gives none;
  - `deprecated`: known to be false, kept so that no import reinstates it.
- A fact is a claim and its support. The claim, property, value and lang, is its
  identity within a record and author; the support, `source_url`, `origin`, `rank` and
  `original_value`, is what the latest write of the claim sent. Writing a claim that
  is live bumps `updated_at` and replaces its support; one source per claim and
  author, never a list. A claim never changes: a different value or lang is a new
  row, and a replacement retires the old row and inserts a new one.
- An author re-sending a value with rank `deprecated` deprecates their own row and
  nothing else; another author's row of the same value stays as it is.
- Known-false facts are kept with rank deprecated, so a wrong date of birth or an outdated
  QID is not reinstated when a job finds it again.
- The author of a fact is an account, which is a user or a job, stored as `author`. A
  write that carries facts, and every call that retires facts, authenticates with a JWT
  bearer token signed with the server's secret key and naming the account; that account
  is the author. Every other write needs one too, as `security.md` sets out.
- `origin` stays on the fact as the mechanism that produced the value, as in zavod. Its
  vocabulary is specified with the zavod integration, not here, and is not an open
  question of this document.
- The export turns facts into statements of one dataset, `everypolitician`.

## Backfilling columns from facts

Lineage lives on the facts. A picking process derives the operational columns from them
under the lineage rules, so that deprecated or false facts are never picked, and the
columns stay simple for logic to query on. Rank only excludes deprecated values from
picking; it is not an order of trust between the others. A missing `label` is picked
from name and alias facts with rigour's name picking; a position's inception and
dissolution columns come from its `inceptionDate` and `dissolutionDate` facts. Tenure
dates are the first picked columns: `start_date`, `end_date`, the term dates and
`declaration_date` come from the Occupancy date facts (`tenures.md`).

Each resource has one picking function, run in every write and every retire
(`logic.md`). Date columns are always picked, the earliest of the most precise values
for a start and the latest for an end; `label` is picked only when it is null. The
label of a person, a body or a position is optional on create when a name or alias fact
is given.

## Open

Scope and vocabulary

- body_type and position_type: do they need names of their own at all, given most
  reconcile material for a type is the names of the positions already aligned to it? If
  they do, an alias array column rather than facts?
- Body validation: "Organization plus Company properties" as the rule, or any FtM property
  accepted on a body?

Rank

- Our own work: a value a person looked up, or a peploop finding with quoted evidence,
  is `research`, or takes the rank of the page it cites?
- `deprecated` shares the column with the source kinds, so a deprecated value forgets
  where it came from. Does it move to a state of its own with the fact state?

Fact state (deferred)

- How a fact is retired beyond `DELETE`, and whether one author may retire another's.
- When a job re-sends a deprecated value: dropped silently, dropped and reported in the
  response, or the write rejected; and whether deprecation attaches to (record,
  property, value) regardless of author, or to one fact row.

Backfill and columns (deferred)

- Whether a territory's `label` becomes optional on create, as it is for persons,
  bodies and positions.
- Which further columns are picked and which are job-set only. Candidates: position
  inception and dissolution.

Export

- Are low-rank facts dropped from the export, or exported with their rank? Which rank is
  the cut.
