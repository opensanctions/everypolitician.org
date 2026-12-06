---
description: Early draft of the domain model, resource by resource — columns hold what the rules query on, facts hold the rest.
date: 2026-12-06
tags: [model, schema, territory, regime, rule, position, body, person, tenure, fact]
---

# Model

An early draft. Resources are named in the singular. Columns hold what logic queries
on; facts hold descriptive and multi-valued data such as names in other languages,
identifiers and source URLs. The candidate position and body types are in
`data/types.yml`, the regimes and their rules in `data/regimes/`.

## Reference data

### territory

Always includes all rigour rows, expanded with more granular units from GeoNames,
Wikidata and other sources.

    id - serial pk
    code - slug (de-bw), unique, nullable
        # rigour codes only; finer units have none
    label - default label
    level - enum from rigour.territory.levels, plus submunicipal
    is_fixed - bool: is this territory controlled by rigour
    is_country - bool
    parent_id - fk territory
    population - int
    status - enum (active, dissolved, historical)
        # dissolved: no longer exists, its holders can still matter;
        # historical: ceased before our temporal scope, set by hand, not from dates
    created_at - ts
    updated_at - ts

    facts: wikidataId, geonamesId, altCode, name, alias, weakAlias

### regime

A regulatory regime mandating the capture of PEP data on specific entities.

    code - slug (FATF)
    label - human name
    summary - markdown text
    description - markdown text
    issuer_id - fk territory
    source_url -
    created_at - ts
    updated_at - ts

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

### body_type

    code - slug (central_bank)
    label -
    description - markdown text
    topics - text[] of FtM topics

### position_type

    code - slug (central_bank.board_member)
    body_type_code - fk body_type, nullable
    role - enum (head, chair, deputy, member, board_member, senior, middle, junior)
    label -
    description - markdown text
    topics - text[] of FtM topics

### position_type_rule

    position_type_code - fk position_type
    rule_code - fk rule
    note - text

## Instances

### body

    id - serial pk
    body_type_code - fk body_type
    territory_id - fk territory
        # the territory that entrusts the function, or for a non-state body the area it
        # governs; seat is where it sits
    seat_id - fk territory, nullable
    label -
    status - enum (active, dissolved, historical)
        # as on territory
    expected_size - int
    created_at - ts
    updated_at - ts

    facts: ftmId, name, alias, wikidataId, website

### position

    id - serial pk
    position_type_code - fk position_type, nullable
    territory_id - fk territory
        # equals the body's territory_id when body_id is set
    body_id - fk body, nullable
    label -
    status - enum (active, dissolved, historical)
        # as on territory
    expected_holders - int
    created_at - ts
    updated_at - ts

    facts: ftmId, name, alias, wikidataId, inceptionDate, dissolutionDate

### position_successor

Position A replaced position B. A table rather than a column, so splits and joins can
be modelled. Records that the two are distinct positions, so they are never merged
(minister of X becomes minister of X and Y).

    predecessor_id - fk position
    successor_id - fk position

### position_page

A link between a position and a URL which may describe the position, including naming
its current holders. Used by an agentic workflow to try and extract them.

    id - serial pk
    position_id - fk position
    url -
        # the same URL can link to several positions
    status - enum (candidate, attached, rejected, broken)
    origin - free text (wikipedia reference, search result, ...)
    read_at - ts
    created_at - ts
    created_by - fk user
    updated_at - ts

### person

    id - serial pk
    label -
    suppressed_at - ts, nullable
    suppressed_reason - enum (expired, dead, nonpep), nullable
        # suppression hard-deletes the person's facts except ftmId and wikidataId,
        # scrubs them from audit_log, clears label and deletes their tenures
    created_at - ts
    updated_at - ts

    facts: ftmId, name, alias, birthDate, deathDate, gender, birthPlace, nationality,
           country, wikidataId, sourceUrl
        # country: where they hold office, not citizenship

### tenure

Exported as FtM Occupancy.

    id - serial pk
    person_id - fk person
    position_id - fk position
    start_date - text, partial ISO date (2019, 2019-05)
    end_date - text, partial ISO date
    term_start - text, partial ISO date
    term_end - text, partial ISO date
    declaration_date - text, partial ISO date
    status - enum (current, ended, unknown), nullable
        # null = derived from dates, as in zavod's occupancy_status
    origin - free text (e.g. an extraction process)
    created_at - ts
    updated_at - ts

    facts: ftmId, sourceUrl

## Cross-cutting

### fact

Key-value statements about any resource, similar to the OpenSanctions statement model:
aliases in other languages, IDs, source URLs and other extra properties. The export
turns them into statements.

    id - serial pk
    resource - resource name
    resource_id - text
    property - FtM property name where the resource maps to an FtM schema, else from a
               controlled list per resource
    value - text
    original_value - text, the raw value before cleaning
    lang -
    source_url -
    origin - what produced the value (wikidata, geonames, manual), controlled list
    rank - enum (primary, secondary, unsourced, deprecated)
        # primary: e.g. a government page; secondary: Wikipedia or the press;
        # deprecated: a value we decided we don't want, kept to suppress it
        # (unlike deleted_at, which marks a value replaced by a newer one, a
        # deprecated value must not be reinstated when an import finds it again)
    created_at - ts
    created_by - fk user
    checked_at - ts, a person confirmed the value is still true
    checked_by - fk user
    deleted_at - ts, facts are never updated: a replacement sets deleted_at and inserts
                 a new fact

### audit_log

    resource - resource name
    resource_id - text
    subject - resource name
    subject_id - text
    action -
    before - jsonb
    after - jsonb
    user - fk user
    at - ts

### user

    id - serial pk
    email - text unique
    api_token - text unique
    created_at - ts
    signed_in_at - ts

## Open

- `user.api_token` against the per-job API keys in `stack.md`: whether jobs and users
  are one table or two, and what `created_by` on a fact or page points at when a job
  wrote it.
- The fact's trust metadata in `spec.md` against `rank`, `origin`, `checked_by` here:
  whether these are the same thing.
