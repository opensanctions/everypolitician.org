---
description: The domain model, resource by resource — what each resource is for and the decisions behind it; the tables in cadre/model/ hold the columns.
date: 2026-12-08
tags: [model, schema, territory, regime, rule, position, body, person, tenure, fact, reconcile]
---

# Model

Resources are named in the singular. Columns hold what logic queries on; facts hold
descriptive and multi-valued data such as names in other languages and source URLs;
records hold external identifiers. Resource IDs are serial per table; the API uses the
integer, the export mints `ep-<resource>-<serial>`. The columns themselves, with their
constraints and the comments that explain them, are the tables in `cadre/model/`; this
document says what each resource is for and which decisions shaped it.

Timestamps are the database's. Everything carries `created_at` and `updated_at`, which
moves on every write that names the row; resources also have `changed_at`, which moves
only when a column value, a record or a fact actually changes (`cadre/model/base.py`).

## Reference data

- **territory**: always includes all rigour rows, expanded with finer units from
  GeoNames, Wikidata and other sources. Only rigour rows have a `code`. Status
  `dissolved` means the territory no longer exists but its holders can still matter;
  `historical` means it ceased before the data's temporal scope and is set by hand. A
  rigour territory is never merged away.
- **regime**: a regulatory regime mandating the capture of PEP data, issued by a
  territory. Its **rules** each cover position types at territory levels, with a
  minimum population, a scope relative to the issuer, and the periods after office the
  regime demands and allows. The links from a rule to its position types are written
  with the rule.
- **body_type** and **position_type**: what bodies and positions are aligned to, and
  what rules name. Their topics are the FollowTheMoney topics the export derives for
  what is aligned; their examples are names of instances.

- **world**: one row holding the world version, which every write to a territory,
  regime, rule, body type or position type moves on. Computation over the policy side
  is cached by it (`logic.md`).

The candidate types are in `data/types.yml`, the regimes and rules in `data/regimes/`.

## Instances

- **body**: an organisation positions sit in, state or not. Its territory is the
  jurisdiction, a party's or a church's subnational organisation being a body of its
  own in its territory; its seat is where it sits; its parent is the body it is part
  of, a committee's legislature.
- **position**: its territory is the one that entrusts the function, always set and
  independent of the body's, since most positions have no body and some (diplomats)
  sit in a body elsewhere; a write that gives none takes the body's. Its FtM
  `country` and `subnationalArea` are facts derived from it: the nearest territory on
  its chain that rigour marks as an FtM country value, and the labels of those below
  (`facts.md`). A position whose territory, or any territory above it, is
  `historical` is historical whatever the write says; otherwise its status is as
  written. Its type is null until aligned.
- **position_successor**: position A replaced position B at a point in time, a
  temporal statement. A table rather than a column, so splits and joins can be
  modelled; as a consequence the two are distinct positions and never merged.
- **position_page**: a URL that may describe a position, its holders included, used by
  an agentic workflow to extract them. An internal artefact of the position, deleted
  with it.
- **person**: a label, the birth and death dates picked from its facts, and a
  tombstone; everything else is facts.
- **tenure**: one person holding one position for one term, the Occupancy of the
  export. Its ends are records, not foreign keys, resolved on every read
  (`identity.md`); its date columns and `ended_on`, the date it counts as over from,
  are picked from its facts (`tenures.md`).

## Cross-cutting

- **record**: one external identifier of one resource, and the handle merges and splits
  move. Lookup by external ID and every write land here (`identity.md`).
- **fact**: key-value statements about any resource, attached to one of its records, in
  the style of the OpenSanctions statement model; the export turns them into
  statements. Ids are 64-bit, since retired facts keep theirs and imports that retire
  and re-add a record's facts on every run use new ones (`facts.md`).
- **reconcile**: one derived row per live resource of every reconcilable type, never
  written by a job (`reconcile.md`).
- **account**: a user or a job, the author of every fact. Secrets are stored hashed;
  roles are slugs in a text array, never empty.

## To build

- **audit_event**: one row per write call (`audit_log.md`). It holds the account, the
  action (the route), the note, the request body as JSONB, the records a merge, attach
  or split moved, from and to, and the database time. The body is nullable, since a
  call may have none and removal may drop it. There is no `updated_at`, since an event
  is not edited. Ids are 64-bit, as for facts.
- **audit_resource**: one row per resource an event touched. It names the resource by
  type and by its id or, for reference resources, its code, and is indexed for the
  history of one resource. It has no foreign key to the resource, so a deleted resource
  keeps its history.
- **Removal**: the states in which a person's data stops being processed
  (`removal.md`).

## Open

- Diplomats may need a second territory on position: the state they are sent to,
  beside the state that entrusts them.
