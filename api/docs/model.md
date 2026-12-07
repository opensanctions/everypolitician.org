---
description: Early draft of the domain model, resource by resource — columns hold what the rules query on, facts hold the rest.
date: 2026-12-07
tags: [model, schema, territory, regime, rule, position, body, person, tenure, fact, reconcile]
---

# Model

An early draft. Resources are named in the singular. Columns hold what logic queries
on; facts hold descriptive and multi-valued data such as names in other languages and
source URLs; records hold external identifiers. Resource IDs are serial per table; the
API uses the integer, the export mints `ep-<resource>-<serial>`. The candidate position
and body types are in `data/types.yml`, the regimes and their rules in `data/regimes/`.

Timestamps are set by the database. Resources, records, facts, links
(position_type_rule, position_successor) and position pages carry `created_at` and
`updated_at`; `updated_at` moves on every write that names the row, whether or not
anything changed. Resources also have `changed_at`, which moves only when a column
value, a record or a fact of the resource actually changes; the others have none. The
audit log is append-only and carries `created_at` only.

## Reference data

### territory

Always includes all rigour rows, expanded with more granular units from GeoNames,
Wikidata and other sources.

    id - serial pk
    code - slug (de-bw), unique, nullable
        # rigour codes only; finer units have none
    label - default label
    level - enum from rigour.territory.levels, plus submunicipal
    is_country - bool
    parent_id - fk territory
    merged_into_id - fk territory, nullable
        # as on person; never set on a rigour territory
    population - int
    status - enum (active, dissolved, historical)
        # dissolved: no longer exists, its holders can still matter;
        # historical: ceased before our temporal scope, set by hand, not from dates
    created_at - ts
    updated_at - ts
    changed_at - ts

    facts: altCode, name, alias, weakAlias

### regime

A regulatory regime mandating the capture of PEP data on specific entities.

    code - slug (FATF)
    label - human name
    summary - markdown text
    description - markdown text
    issuer_id - fk territory
        # written as a territory record, e.g. rigour/eu
    source_url -
    created_at - ts
    updated_at - ts
    changed_at - ts

### rule

    code - slug (EU-AMLR-SOE-STATE)
    regime_code - fk regime
    label - descriptive label
    citation - legal citation
    quote - direct quote
    levels - text[] of levels
        # any = 7 values
    min_population - int
    after_office_minimum - int, days
        # the regime requires at least this; null = never lapses
    max_retention - int, days
        # the rule stops applying after this; null = no end
    scope - enum (domestic, foreign, io, any)
    created_at - ts
    updated_at - ts
    changed_at - ts

### body_type

    code - slug (central_bank)
    label -
    description - markdown text
    topics - text[] of FtM topics
    examples - text[] of instance names
    created_at - ts
    updated_at - ts
    changed_at - ts

### position_type

    code - slug (central_bank.board_member)
    body_type_code - fk body_type, nullable
    role - enum (head, chair, deputy, member, board_member, senior, middle, junior)
    label -
    description - markdown text
    topics - text[] of FtM topics
    examples - text[] of instance names
    created_at - ts
    updated_at - ts
    changed_at - ts

### position_type_rule

    position_type_code - fk position_type
    rule_code - fk rule
        # pk (position_type_code, rule_code); written with the rule
    note - text
    created_at - ts
    updated_at - ts

## Instances

### body

    id - serial pk
    body_type_code - fk body_type, nullable
        # null until the body is aligned to a type
    territory_id - fk territory
        # the jurisdiction, for state and non-state bodies alike: a party's or a
        # church's subnational organisation is a body of its own in its territory;
        # seat is where it sits
    seat_id - fk territory, nullable
    parent_id - fk body, nullable
        # the body this one is part of: a committee's legislature, a party's
        # national organisation
    label -
    merged_into_id - fk body, nullable
        # as on person
    status - enum (active, dissolved, historical)
        # as on territory
    expected_size - int, nullable
    created_at - ts
    updated_at - ts
    changed_at - ts

    facts: name, alias, website

### position

    id - serial pk
    position_type_code - fk position_type, nullable
    territory_id - fk territory
        # always set, and independent of the body's territory_id: most positions have
        # no body, and some (diplomats) sit in a body elsewhere
    body_id - fk body, nullable
    label -
    merged_into_id - fk position, nullable
        # as on person
    status - enum (active, dissolved, historical)
        # as on territory
    expected_size - int, nullable
    created_at - ts
    updated_at - ts
    changed_at - ts

    facts: name, alias, inceptionDate, dissolutionDate

### position_successor

Position A replaced position B at a point in time: a temporal statement. A table rather
than a column, so splits and joins can be modelled. As a consequence the two are distinct
positions and never merged (minister of X becomes minister of X and Y).

    predecessor_id - fk position
    successor_id - fk position
        # pk (predecessor_id, successor_id)
    source_url - nullable
    note - text, nullable
    created_at - ts
    updated_at - ts

### position_page

A link between a position and a URL which may describe the position, including naming
its current holders. Used by an agentic workflow to try and extract them.

    id - serial pk
    position_id - fk position, on delete cascade
        # pages are an internal artefact of the position and go with it
    url -
        # the same URL can link to several positions
        # unique (position_id, url)
    status - enum (candidate, attached, rejected, broken), default candidate
    method - how the URL was found (wikipedia reference, search result, ...), nullable
    read_at - ts, nullable
    created_at - ts
    author - fk account, nullable
    updated_at - ts

### person

    id - serial pk
    label -
    merged_into_id - fk person, nullable
        # tombstone of a merged-away row, permanent; the lower id survives (identity.md)
    suppressed_at - ts, nullable
    suppressed_reason - enum (expired, dead, nonpep), nullable
        # suppression hard-deletes the person's facts but keeps the records,
        # scrubs them from audit_log, clears label and deletes their tenures
    created_at - ts
    updated_at - ts
    changed_at - ts

    facts: name, alias, birthDate, deathDate, gender, birthPlace, nationality, country,
           sourceUrl
        # country: where they hold office, not citizenship

### tenure

Exported as FtM Occupancy. A resource of its own with records per source; the same term
from two sources is folded by a tenure merge. The two ends are records, resolved on read
(`identity.md`); the date columns are picked from facts (`tenures.md`).

    id - serial pk
    person_namespace - text
    person_key - text
        # a record of the person; no foreign key, indexed together
    position_namespace - text
    position_key - text
        # a record of the position; no foreign key, indexed together
    merged_into_id - fk tenure, nullable
        # as on person
    start_date - text, partial ISO date (2019, 2019-05)
    end_date - text, partial ISO date
    term_start - text, partial ISO date
    term_end - text, partial ISO date
    declaration_date - text, partial ISO date
    status - enum (current, ended, unknown), default unknown
    created_at - ts
    updated_at - ts
    changed_at - ts

    facts: sourceUrl

## Cross-cutting

### record

One external identifier of one resource, and the handle merges and splits move. Lookup
by external ID and every write land here. See `identity.md`.

    resource - resource name
    namespace - text, format-validated only; `ep` keys must be integers, `wikidata`
                keys must be QIDs
    key - text
        # pk (resource, namespace, key)
    resource_id - fk to the resource table
    created_at - ts
    updated_at - ts
        # moves whenever a write names the record; an old one marks a stale key

### fact

Key-value statements about any resource, similar to the OpenSanctions statement model:
aliases in other languages, IDs, source URLs and other extra properties. The export
turns them into statements. Rules and open questions in `facts.md`.

    id - bigserial pk
        # 64-bit: retired facts keep their ids, and imports that retire and re-add a
        # record's facts on every run use new ones
    resource - resource name
    namespace - fk record
    key - fk record
    property - FtM property name of the resource's schema
    value - text
    original_value - text, the raw value before cleaning; null when cleaning changed
                     nothing
    lang -
    source_url -
    origin - what produced the value (wikidata, geonames, manual), controlled list
    rank - enum (authority, media, web, research, unsourced, deprecated), default
           unsourced
        # the kind of source, defined in facts.md; deprecated: a value we decided we
        # don't want, kept to suppress it
        # (unlike deleted_at, which marks a value replaced by a newer one, a
        # deprecated value must not be reinstated when an import finds it again)
    created_at - ts
    updated_at - ts, bumped when the same claim is written again, which also
                 replaces source_url, origin, rank and original_value
    author - fk account
        # the bare name is a deliberate exception to the _id rule
    checked_at - ts, a person confirmed the value is still true
    checked_by - fk account
    deleted_at - ts, a claim never changes: a replacement sets deleted_at and inserts
                 a new fact

### reconcile

One row per live resource of every reconcilable type, derived from the resource, its
facts, its records and its neighbours; see `reconcile.md`. Never written by a job.

    resource - resource name
    key - text, the id, or the code for the reference resources; pk with resource
    text - tsvector, GIN
    territory_ids - int[], GIN, the resource's own territories
    adjacent - text[], GIN, neighbours as resource:id
    indexed_at - ts

### audit_log

    resource - resource name
    resource_id - text
    subject - resource name
    subject_id - text
    action -
    before - jsonb
    after - jsonb
    account_id - fk account
    created_at - ts
        # append-only: entries are never updated

### account

A user or a job. The author of every fact and audit entry.

    id - serial pk
    kind - enum (user, job)
    name - text
        # who the account is: a job's name or a person's; a label, not a key
    email - text unique, nullable
    secret - text, nullable
        # a hash, never the plain secret
    roles - text[] of role slugs, never empty, default {visitor}
    created_at - ts
    updated_at - ts

Merges and splits are audit entries listing the records moved, from and to; there is no
separate merge log.

## Open

- Diplomats may need a second territory on position: the state they are sent to,
  beside the state that entrusts them.
