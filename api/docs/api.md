---
description: Conventions of the HTTP API — addressing by id, record key or code, write semantics, merges, reads, the error body — and the questions still open.
date: 2026-12-08
tags: [api, http, records, errors, pagination, merging]
---

# API

What the API does the same way for every resource. The routes, parameters and shapes
themselves are in the OpenAPI document (`/docs`), whose description states these
conventions for API clients, and the shapes in `cadre/shapes/` carry the meaning of
every field. cadet's README says the same from a job author's seat.

## Rules

Addressing

- Everything sits under `/api/1`. Resources are plural in paths and carry integer IDs:
  `GET /territories/12`. The `ep-territory-12` form is the export's entity ID, not the
  API's.
- Every record-addressed resource (territories, bodies, positions, persons, tenures) is
  also addressed by any of its records: `GET /territories/r/wikidata/Q985`. On creation
  a resource gets an `ep` record holding its own ID, so `/r/ep/12` and `/12` are the
  same thing. Namespace and key formats are in `cadre/keys.py`.
- Body types, position types, regimes and rules are reference resources: they carry no
  records, their code is the primary key and the only address, and references between
  them are codes. A regime's issuer is a territory, so it is a record.

Writes

- Writes are `PATCH /<resource>/r/{namespace}/{key}`, or `/{code}`: a key nothing holds
  creates and answers 201; otherwise the holder is updated and the answer is 200. The
  application's IDs are never minted by a client, so a write to an unknown `ep` key is
  404.
- A write changes only the fields it gives, as in JSON Merge Patch, so several jobs can
  write one resource, each sending only what it knows. Records are only ever added by a
  write.
- References to other resources in a body are records, never IDs. `same_as` attaches
  further records, merging the resources that hold them first.
- A write route commits once, after the logic ran; a failure anywhere leaves nothing
  behind.
- `DELETE` removes a resource and all its records; the keys are free afterwards. A
  delete is refused while any row still refers to the resource, by ID or by one of its
  records.

Merges

- `POST /<resource>/_merge` folds the resources holding the given records into the one
  with the lowest id (`identity.md`); `same_as` on a write does the same. A merge a
  rule refuses is 409: a position and its successor, a territory or body and its
  ancestor, a territory of rigour's as the loser, tenures whose ends or dates
  contradict.
- A tombstone is never listed. A `GET` on one redirects to the survivor; any other call
  by that id is 409 naming it. Calls by record key never reach a tombstone, since its
  records moved.

Authentication and authorization

- Reads are open to anonymous callers; every write needs an account whose roles permit
  it, named by a bearer token. Accounts, tokens and roles are in `security.md`.

Reads

- Every read includes the resource's `records`. `updated_at` moves on every write;
  `changed_at` only when a value differs from what was stored or a record is newly
  attached, so a consumer can tell a touch from a change. Every timestamp is the
  database's, so the timestamps of one write agree.
- Single reads and write responses embed the resource's live facts across all its
  records; lists don't.
- Lists take `limit` and `offset` and answer `results`, `total`, `limit`, `offset`, in
  ID order. A list filter is a query parameter that can repeat: values of one parameter
  are alternatives, different parameters must all hold. A code nothing holds matches
  nothing, an empty page rather than 404.

Errors

- Every non-2xx response has one body: `detail`, one sentence, and `errors`, a list of
  `{loc, msg, type}` items naming the fields concerned, empty when none can be named.
- 400 is a request the API will not apply, whether malformed (validation, not 422) or
  breaking an integrity rule. 404 is an address nothing matches. 409 is a record held
  by another resource, or a refused merge. 401 is a call that needs an account and has
  no valid bearer token, or is denied while anonymous. 403 is a call the account's
  roles do not permit. 500 says nothing beyond "internal server error".

Resources

- Territories: `jobs/territory_base` writes rigour's set and is the truth for their
  names; its docstring says how. No list filters yet.
- Bodies and positions: `aligned=false` on positions is the queue of positions without
  a type. A position's successors and pages hang off it under `/successors` and
  `/pages`; `/position-pages?status=` is the paged queue of the page workflow.
- Persons: no filters. Admin restricts, suppresses and releases a person under
  `/_restrict`, `/_suppress` and `/_release` (`removal.md`).
- Tenures: dates are written as Occupancy facts and read as picked columns; a write
  with a new key folds into its one structural match (`tenures.md`).
- Facts: the inline block on every record-addressed write, the per-record listing and
  the retire routes (`facts.md`).
- Reference resources: `jobs/regime_data` owns their data, writing `data/` whole and
  deleting what the files no longer list.

## Open

Authentication

- JWT expiry and revocation: JWTs carry no expiry for now.

Writes

- How a record leaves a resource: a `DELETE` on the record, or only through a split.

Reads

- Territory list filters, which arrive with the first job that needs one (by level or
  parent are the candidates).
- Whether reads embed the parent or related resources, or only IDs.
- Whether `records` on every read stays cheap once resources carry dozens of them.
