---
description: Facts — per-attribute statements about resources with lineage and quality metadata, the decisions behind them, and how columns are picked from them.
date: 2026-12-08
tags: [facts, statements, lineage, followthemoney, api, export]
---

# Facts

A fact is one attribute value of one resource, attached to one of its records (a
namespace and key, see `identity.md`): a property, a value, and lineage and quality
metadata for that value alone. It is the FollowTheMoney statement model at small scale,
where entities are only assembled from statements at export and that is what makes
merging lazy. Multi-valued and descriptive data (names in other languages, source URLs)
live as facts; logic queries columns. The write block, the read shapes and the retire
routes are in the OpenAPI document; `cadre/logic/fact.py` holds the rules.

## Rules

- Resources with facts: territory, body, position, person, tenure. None on regime, rule,
  body type or position type. Properties are those of the resource's FollowTheMoney
  schema: Person, Position, Occupancy, Territory, and for bodies Organization with
  Company allowed as well, since bodies are not exported. External identifiers are not
  facts but records.
- Facts are written inline with the resource and attach to the record the path
  addresses, never to `same_as`. The block only adds; removing a fact is a separate call
  on the fact routes, never a side effect of a resource write. Retiring sets
  `deleted_at` and keeps the row. Any account that may write the resource may retire any
  author's fact.
- Values are cleaned by their property type, and a value that fails rejects the write
  whole, so a job cleans before it sends. `original_value` keeps what was sent when
  cleaning changed it.
- A fact is a claim and its support. The claim, property, value and lang, is its
  identity within a record and author; the support, source URL, origin, rank and
  original value, is what the latest write of the claim sent. A claim never changes: a
  replacement retires the old row and inserts a new one. The same value from two
  authors is two rows; export and derivation sort them out.
- `rank` names the kind of source, plus the verdict `deprecated` for a value known to be
  false, kept so that no import reinstates it; the kinds are defined on `Rank` in
  `cadre/model/fact.py`. Rank is not an order of trust: it only excludes deprecated
  values from picking. An author re-sending a value as deprecated deprecates their own
  row and nothing else.
- `derived` marks the facts cadre produces from data it already holds. A derived
  fact sits on the resource's own `ep` record, is authored by the account whose write
  produced it, and is replaced by the write that changes what it follows; a merge
  retires the ones the loser brought. A write may neither send the rank nor assert a
  derived property: the error names the field to set instead. The first instance: a
  position's `country` and `subnationalArea` follow its territory (`model.md`).
- A job drops the values its source no longer has by diffing: it writes its facts, reads
  the facts in the response, and retires the ones it did not send. Which facts the diff
  covers is the job's rule: `territory_base` treats rigour as the truth for territory
  names, so it retires any name rigour lacks, whoever wrote it. Derived facts are never
  the job's and a diff leaves them alone.
- The author of a fact is the account behind the bearer token, a user or a job.
- `origin` stays on the fact as the mechanism that produced the value, as in zavod. Its
  vocabulary is specified with the zavod integration, not here.
- The export turns facts into statements of one dataset, `everypolitician`.

## Picking columns from facts

Lineage lives on the facts. Each resource's picking function derives its operational
columns from its live, non-deprecated facts, in every write and every retire
(`logic.md`), so the columns stay simple for logic to query on. A missing `label` of a
person, body or position is picked from name and alias facts with rigour's name
picking, so the label is optional on create when such a fact is given. A person's
birth and death dates are the earliest of the most precise `birthDate` and
`deathDate` facts. Tenure dates, `ended_on` and status are picked from the Occupancy
date facts (`tenures.md`): a start takes the earliest of the most precise values, an
end the latest. Territories have no picking function yet.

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
- Picking disagrees with itself on deprecation across authors: the pick in a write that
  deprecates a value drops every author's copy of it, while a later repick, on retire or
  tenure merge, uses the other authors' rows again. A fix for a round of its own.

Fact state (deferred)

- How a fact is retired beyond `DELETE`.
- When a job re-sends a deprecated value: dropped silently, dropped and reported in the
  response, or the write rejected; and whether deprecation attaches to (record,
  property, value) regardless of author, or to one fact row.

Picking (deferred)

- Whether a territory's `label` becomes optional on create, as it is for persons,
  bodies and positions, which needs a territory picking function.
- Which further columns are picked and which are job-set only. Candidates: position
  inception and dissolution from `inceptionDate` and `dissolutionDate` facts.

Derivation

- A reprocess task that re-derives a position's facts after its territory's label
  changes, or for positions written before derivation existed.
- Whether a body's `country`, `jurisdiction` and `mainCountry` facts are derived from
  its territory and refused on writes, as a position's are.

Export

- Are low-rank facts dropped from the export, or exported with their rank? Which rank is
  the cut.
