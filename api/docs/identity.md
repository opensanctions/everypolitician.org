---
description: Identity of resources — records as the handle for external IDs and for merging and splitting, writes by key, the IDs the export mints.
date: 2026-12-06
tags: [identity, records, merging, deduplication, identifiers, wikidata, zavod, export]
---

# Identity

Each row in a resource table describes one logical thing: one person, one position, one
body, one territory, one tenure. That is post-merge. Below it sits a record layer: the
many IDs jobs bring with them, each belonging to one resource, which is what merges and
splits move.

## Prior art

In FollowTheMoney and zavod, nothing is merged until export. Every statement carries the
source's `entity_id` and a `canonical_id`; a resolver holds a graph of edges between IDs,
each edge a judgement (positive, negative, unsure) with a score, a user and timestamps.
Changing an edge changes the grouping at the next export, so merges and unmerges cost
nothing. Canonical IDs are random `NK-` IDs, or the Wikidata QID for persons; splits are
manual; retired IDs stay published as referents for six months so consumers can re-key.

That lazy scheme does not carry over to resource tables, where a person row must already
be the merged person. The record below is the FtM entity ID made explicit: the unit that
survives merges and can be moved out again.

## Records

- A record is one (namespace, key) pair of one resource type: `wikidata/Q7747` on a
  person, `geonames/2950159` on a territory, a crawler's dataset and its entity ID. It is
  unique per (resource type, namespace, key), so one external ID is on at most one live
  resource. A resource holds many records; one job can hold several on one resource (the
  copy of a parliamentarian from the page about one term).
- Namespaces are many and ad hoc, not a controlled list; the API validates their format
  only: a namespace is a slug, a key passes FollowTheMoney's entity ID check. Two are
  special and validate their keys: `ep`, whose keys are the application's own IDs, for
  writes without an external key, including UI edits; and `wikidata`, whose keys must
  be QIDs. Every resource gets its `ep` record when it is created, so the application's
  IDs are looked up and written to like any other key; an unknown `ep` key never
  creates.
- Any account can write to any namespace. Who said what is the account on the fact.
- Facts join on (resource type, namespace, key), not on the resource row.
- Lookup by external ID is a record lookup: "the person for Q7747".
- A re-keyed crawler, or a QID that Wikidata merged away, is a new record beside a stale
  one; its `updated_at` shows the staleness. The API holds no Wikidata logic: sending the new
  key and deprecating the old is the job's business. QIDs are a namespace like any other
  and never become a resource's ID.

## Writing by key

Writes address record keys, never the application's IDs:

    PATCH /api/1/persons/r/wikidata/Q7747
    {
      "label": "X",
      "same_as": [["zavod", "..."]],
      "facts": {"<prop>": [{"value": "...", "rank": "authority", "source_url": "..."}]}
    }

The write follows the record to whatever resource holds it now. A key with no record
creates a resource and the record. With `same_as`, the new record is attached to the
resource that holds the named records instead. Attach is a merge judgement and is
audit-logged as one.

## Merge and split

- Never across resource types. People, positions, bodies, territories and tenures merge.
  The API only writes non-rigour territories, so a rigour territory is never merged away.
- Merge is a job action as much as a human one. The application does not build an entity
  resolution pipeline; resolution is a job that calls reconciliation and then merges.
- A merge moves the loser's records to the survivor, tombstones the loser with
  `merged_into_id`, and touches no facts. The lower ID survives. Diverging facts on the
  survivor, two dates of birth, are fine; picking decides the columns.
- Split is the primitive: some records move to a new resource with a fresh ID.
  Tombstones are permanent and never revived. A `GET` on a tombstone redirects to the
  survivor.
- The audit log is the merge log: a merge or split is logged as the records moved, from
  and to. Undoing an over-eager job's merges is a job that reads the log and splits, not
  an API feature. No judgement, score or reason fields.
- `position_successor` is the merge block list for positions: a position is never merged
  with its successor. A list of blocked merges written on split is a future option, not a
  requirement.
- A tenure is a resource of its own, with records per source. Folding the same term from
  Wikidata and a parliament crawler is a tenure merge. A person who holds a position for
  several terms has one tenure per term, each with its own keys.
- A tenure states its person and position ends as (namespace, key) pairs, resolved to
  resource rows through the record table on read. A merge that moves those records so
  moves the tenure with no update. While a tenure names one of its records, a person or
  position is not deleted.

## IDs

The application mints serial IDs per resource type, and the API addresses resources by
the integer. The export prefixes them, `ep-person-123`, `ep-position-123`, `ep-body-123`,
`ep-territory-123`, `ep-tenure-123`, as the entity IDs of the FtM export; the tenure is
the exported Occupancy. The export writes no referents.

## Open

Tenures

- On a person split, which tenures go with the split-off records: those whose person end
  names a moved record, automatically, or a per-tenure decision.
- Tenure merge rules: same person and position resources required; what else.

Attach and merge rules

- `same_as` naming records that sit on two different resources: merge them as a side
  effect, or reject the write. Rejected with 409 until decided.
- Who may split: humans only, or jobs too.
- Territory merges: what the hierarchy expansion checks. Position merges beyond the block
  list: same territory, same body, type mismatch.
- The body-position link is a column. Does it become picked from what records assert, so
  a body split takes its positions along?

Records over time

- Do stale records ever get retired, or stay on the resource forever with an old
  `updated_at`?
- Namespace conventions, since they are uncontrolled. For zavod: one namespace with
  canonical IDs, or one per dataset with source entity IDs.
- Expected merge rate once imports run, which decides whether record moves need to be
  cheap.

Export

- Whether records become FtM identifier properties on export (`wikidataId` from the
  `wikidata` namespace), and whether that mapping is a logic-layer concern rather than a
  fact.
