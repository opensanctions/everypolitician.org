---
description: Conventions of the HTTP API as built — addressing by id and by record key, write semantics, pagination, the error body — and the questions still open.
date: 2026-12-06
tags: [api, http, records, errors, pagination, territory]
---

# API

What the API does the same way for every resource, written down as each piece gets
built. Territories are the first resource; the rules below are stated for all.

## Rules

Addressing

- Everything sits under `/api/v1`. The OpenAPI document is at `/openapi.json`, the
  interactive docs at `/docs`.
- Resources are plural in paths and carry integer IDs: `GET /territories/12`. The
  `ep-territory-12` form is the export's entity ID, not the API's.
- Every resource is also addressed by any of its records: `GET
  /territories/r/wikidata/Q985`. On creation a resource gets an `ep` record holding its
  own ID, so `/r/ep/12` and `/12` are the same thing.
- Namespaces are slugs: `^[a-z0-9]+(-[a-z0-9]+)*$`. Keys pass FollowTheMoney's entity
  ID check: `^[0-9a-zA-Z]([0-9a-zA-Z.-]*[0-9a-zA-Z])?$`, at most 200 characters. `ep`
  keys are positive integers, `wikidata` keys are QIDs.

Writes

- Writes are `PUT /<resource>/r/{namespace}/{key}`. A key no resource holds creates one
  and answers 201; otherwise the resource holding the key is updated and the answer is
  200. A write to an unknown `ep` key is 404: the application's IDs are never minted by
  a client.
- The body is the whole resource: a column left out takes its default. Records are only
  ever added by a write.
- References to other resources in a body are records, never IDs:
  `"parent": {"namespace": "rigour", "key": "de"}`. An unknown reference is 404 with
  `loc` on the field.
- `same_as` lists further records to attach to the resource the write addresses. A
  record attached to another resource of the same type is 409; the write is rejected
  whole.
- Write routes commit once, after the logic ran; a failure anywhere leaves nothing
  behind.

Reads

- Every read includes the resource's `records`, each with `first_seen` and
  `last_seen`. `last_seen` moves whenever a write names the record again.
- Every timestamp is the database's, so the timestamps of one write agree.
- Lists take `limit` (1 to 1000, default 100) and `offset` and answer `results`,
  `total`, `limit`, `offset`, in ID order.

Errors

- Every non-2xx response has one body: `detail`, one sentence, and `errors`, a list of
  `{loc, msg, type}` items naming the fields concerned, empty when none can be named.
  `loc` follows FastAPI's convention: `["body", "same_as", 0]`, `["path"]`,
  `["query", "limit"]`.
- 400 is a request the API will not apply, whether malformed (validation, not 422) or
  breaking an integrity rule: a code already in use, a territory as its own parent, a
  key that fails the format check. 404 is an address nothing matches. 409 is a record
  held by another resource. 405 is the wrong method. 500 says nothing beyond "internal
  server error".

Territories

- Columns: `code`, `label`, `level` (rigour's six plus `submunicipal`), `is_country`,
  `is_fixed` (controlled by rigour), `status` (`active`, `dissolved`, `historical`),
  `parent`. The `rigour` namespace holds rigour's codes; `jobs/territory_base` writes
  all of rigour's territories with their Wikidata QID as a second record.

## Open

Writes

- `same_as` naming a record held by another resource: keep rejecting, or merge as a side
  effect once merging exists.
- How a record leaves a resource: a `DELETE` on the record, or only through a split.
- Whether a write may omit columns and keep what is stored, once facts carry the
  descriptive data and columns are picked from them.
- `DELETE` on resources, if ever: suppression on persons is a status, not a delete.

Reads

- List filters, which arrive with the first job that needs one (territories by level or
  parent are the candidates).
- Whether reads embed the parent or related resources, or only IDs.
- Whether `records` on every read stays cheap once resources carry dozens of them.
