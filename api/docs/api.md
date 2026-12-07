---
description: Conventions of the HTTP API as built — addressing by id, record key or code, write semantics, pagination and filters, the error body — and the questions still open.
date: 2026-12-07
tags: [api, http, records, errors, pagination, territory, body, position, regime, rule, position_type, body_type, reconcile]
---

# API

What the API does the same way for every resource, written down as each piece gets
built. Territories are the first resource; the rules below are stated for all. Body
types, position types, regimes and rules are reference resources, which differ in
addressing and are covered in their own section.

## Rules

Addressing

- Everything sits under `/api/1`. The OpenAPI document is at `/openapi.json`, the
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

- Writes are `PATCH /<resource>/r/{namespace}/{key}`. A key no resource holds creates one
  and answers 201; otherwise the resource holding the key is updated and the answer is
  200. A write to an unknown `ep` key is 404: the application's IDs are never minted by
  a client.
- A write changes only the fields it gives, as in JSON Merge Patch: a field left out
  keeps its stored value, a field sent as null goes back to what a create would give it
  (null, an empty list, the default status). A create needs every required field, and
  no write may null one; either is 400 on the field. Several jobs can so write one
  resource, each sending only what it knows. Records are only ever added by a write.
- References to other resources in a body are records, never IDs:
  `"parent": {"namespace": "rigour", "key": "de"}`. An unknown reference is 404 with
  `loc` on the field.
- `same_as` lists further records to attach to the resource the write addresses. The
  path key and the `same_as` records are resolved together: held by no resource, the
  write creates one; by one resource, it is written to; by several, they are merged
  as `POST _merge` does and the survivor is written to, answering 200. A merge a
  rule refuses is 409 and rejects the write whole.
- Write routes commit once, after the logic ran; a failure anywhere leaves nothing
  behind.

Merges

- `POST /<resource>/_merge` with `{"records": [ref, ref, ...]}`, at least two, merges
  the resources holding the records into the one with the lowest id and answers 200
  with its detail read. Records all on one resource: a no-op 200. A record no resource
  holds is 404 on `["body", "records", i]`. The caller needs `write` on the resource.
- A merge moves the losers' records to the survivor, so their facts and the tenure
  ends that name them follow; fills the survivor's null columns from the loser, a
  unique column (a territory's code) moving rather than copying; repoints rows that
  name a loser by id, dropping a successor link or page the survivor already has;
  and tombstones each loser with `merged_into_id`. The survivor's `changed_at` moves.
- A merge is refused with 409 when a rule keeps the resources distinct: a position
  and its successor; a territory or body and its ancestor; a territory of rigour's
  as the loser; tenures whose ends resolve to different persons or positions, or
  whose dates contradict (`tenures.md`).
- A tombstone is never listed. `GET /<resource>/{id}` on one answers 301 to the
  survivor; any other call by that id is 409 naming the survivor. Calls by record key
  never reach a tombstone, since its records moved.
- Merges are written to the structured log; audit entries are not built yet.
- `DELETE /<resource>/{id}` and `DELETE /<resource>/r/{namespace}/{key}` remove the
  resource and all its records and answer 204. The keys are free afterwards: a later
  write to one creates a new resource with a new ID. A delete is 400 while any row
  still refers to the resource (a child territory, a body in it, a regime it issues),
  by ID or by one of its records (a tenure naming a person).

Authentication

- A call that needs an account sends `Authorization: Bearer <token>`. Reads are open
  to anonymous callers; every write needs an account whose roles permit it.
- A token starting with `cadre_` is a job secret: `cadre_` and 32 random bytes,
  stored only as its SHA-256 digest in `account.secret`. Any other token is an HS256
  JWT signed with the server's `CADRE_SECRET_KEY` and naming the account as `sub`. The
  API verifies JWTs but does not issue them. Both kinds resolve to the same account.
- A missing or malformed token, an unknown secret, a JWT that fails verification or
  names no account, or any JWT while no secret key is set, is 401. An empty key does
  not affect secrets.
- `cadre account create --kind job --name ... [--email ...] [--role ...]` makes an
  account and prints its id and its secret, once. `cadre account rotate <id>`
  replaces the secret and prints the new one; the old one stops working. `cadre
  account roles <id> <role>...` replaces an account's roles. Both reject an unknown
  role.

Authorization

- Every read route checks `read` on its resource and every write route (`PATCH`,
  `DELETE`, `POST /facts/_delete`) checks `write`. Facts, records, successor links and
  pages take their resource's permission. The roles and what they permit are in
  `security.md`.

Reads

- Every read includes the resource's `records`, each with `created_at` and
  `updated_at`. A record's `updated_at` moves whenever a write names it again.
- `updated_at` on a resource moves on every write; `changed_at` only when a value
  differs from what was stored or a record is newly attached. For a rule, a change to
  its position-type links counts.
- Every timestamp is the database's, so the timestamps of one write agree.
- Lists take `limit` (1 to 1000, default 100) and `offset` and answer `results`,
  `total`, `limit`, `offset`, in ID order.
- A list filter is a query parameter that can repeat. Values of one parameter are
  alternatives; different parameters must all hold. `total` counts the filtered set. A
  code nothing holds matches nothing: the answer is an empty page, not 404.

Errors

- Every non-2xx response has one body: `detail`, one sentence, and `errors`, a list of
  `{loc, msg, type}` items naming the fields concerned, empty when none can be named.
  `loc` follows FastAPI's convention: `["body", "same_as", 0]`, `["path"]`,
  `["query", "limit"]`.
- 400 is a request the API will not apply, whether malformed (validation, not 422) or
  breaking an integrity rule: a code already in use, a territory as its own parent, a
  key that fails the format check. 404 is an address nothing matches. 409 is a record
  held by another resource. 405 is the wrong method. 500 says nothing beyond "internal
  server error". 401 is a call that needs an account and has no valid bearer token,
  or is denied while anonymous. 403 is a call the account's roles do not permit.

Territories

- Columns: `code`, `label`, `level` (rigour's six plus `submunicipal`), `is_country`,
  `status` (`active`, `dissolved`, `historical`), `population`, `parent`. The `rigour` namespace holds rigour's codes; `jobs/territory_base` writes
  all of rigour's territories with their Wikidata QID as a second record, and
  rigour's names as facts of rank `research`: the name and the full name as `name`,
  the strong names as `alias`, the weak names as `weakAlias`. rigour is the truth for
  territory names: after each write the job retires every live fact of those three
  properties that the write didn't send, whoever wrote it, and leaves other
  properties alone.

Bodies

- Columns: `label`, picked from the body's `name` facts, then its `alias` facts, when a
  write leaves it empty; `body_type_code` (null until aligned), `territory` (the
  jurisdiction), `seat`, `parent` (the body this one is part of), `status`,
  `expected_size`. `territory`, `seat` and `parent` are written as records and read as
  IDs; `body_type_code` is a code both ways. A body cannot be its own parent.
- Filters: `/bodies?territory=<id>&body_type=<code>&parent=<id>`.
- A body type is not deleted while bodies use it.

Positions

- Columns: `label`, picked from the position's `name` facts, then its `alias` facts,
  when a write leaves it empty; `position_type_code` (null until aligned), `territory` (the
  territory that entrusts the function, independent of the body's), `body`, `status`,
  `expected_size`. `territory` and `body` are written as records and read as IDs.
- Filters: `/positions?territory=<id>&body=<id>&position_type=<code>&aligned=<bool>`;
  `aligned=false` is the queue of positions without a type.
- A position type is not deleted while positions are aligned to it.

Position successors

- Columns: `predecessor_id`, `successor_id`, `source_url`, `note`. The pair is the
  link's address.
- Writes are `PATCH /positions/r/{namespace}/{key}/successors` with the `successor` as a
  record, required on every write. The write upserts on the pair: 201 when the link is
  new, 200 otherwise, changing only the fields given. An unknown successor is 404 on
  `["body", "successor"]`; a position as its own successor is 400.
- Reads: `GET /positions/{id}/successors` and `/predecessors` list the links, unpaged,
  and so do the same paths under `/positions/r/{namespace}/{key}`.
- `DELETE /positions/{id}/successors/{successor_id}` answers 204, 404 when there is no
  such link. A position is not deleted while a link names it at either end.
- A new, changed or deleted link moves `changed_at` on both positions.

Position pages

- Columns: `position_id`, `url`, `status` (`candidate`, `attached`, `rejected`,
  `broken`; default `candidate`), `method`, `read_at`, `author` (the account that
  created the page, kept on later writes). The position and the URL are the page's
  address.
- Writes are `PATCH /positions/r/{namespace}/{key}/pages` with the `url`, required on
  every write. The write upserts on (position, url): 201 when the page is new, 200
  otherwise, changing only the fields given.
- Reads: `GET /positions/{id}/pages` and `GET /positions/r/{namespace}/{key}/pages`
  list a position's pages, unpaged.
  `GET /position-pages?status=` is the paged queue of the agentic workflow.
- There is no delete. Deleting a position deletes its pages.
- A new or changed page moves its position's `changed_at`.

Persons

- Columns: `label`, picked from the person's `name` facts, then its `alias` facts,
  when a write leaves it empty; a create with neither a label nor such a fact is
  refused. Persons are record-addressed like positions; suppression is not built yet.
- No filters yet.

Reconcile

- `POST /<resources>/_reconcile` ranks the resources of one type against a query, on
  territories, bodies, positions, persons, body types and position types. The body
  carries `names` (free text, each folded into prefix terms), `match` (`any`, the
  default, or `all`), `territory` (ids, a hard filter), `territory_scope` (`below`,
  the default, or `chain`), `adjacent` (`resource:id` strings that boost the rank),
  `like` (a record, or a code for the reference resources, whose own names and
  neighbours become the query and which is left out of the answer), `limit` and
  `offset`. The reference resources take no `territory` and no `adjacent`.
- The answer is a page in rank order, ties by key, each hit the resource's list shape
  plus `score`; `total` counts every match. 400 on `names` when there is nothing to
  search for, 404 on `like` when nothing holds the record or code. The rules of the
  ranking are in `reconcile.md`.
- Reconcile needs the resource's read permission, which anonymous callers hold.

Tenures

- Columns: `person` and `position`, both records and required on create; `status`
  (`current`, `ended`, `unknown`), `unknown` by default.
- Dates are written as Occupancy facts (`startDate`, `endDate`, `periodStart`,
  `periodEnd`, `declarationDate`) and read as the picked columns `start_date`,
  `end_date`, `term_start`, `term_end` and `declaration_date`. A write cannot set the
  columns. The dates also move `status` to `current` or `ended` where they tell; they
  never move it back to `unknown`.
- The ends are stored as the records written, not as IDs, and resolved through the
  record table on every read: a read shows `person` and `position` as written and the
  `person_id` and `position_id` holding those records now. A merge that moves the
  records so moves the tenure with no update. An end naming no record of its resource
  is 404 on `["body", "person"]` or `["body", "position"]`.
- A write with a key no tenure holds folds into the one live tenure with the same
  resolved person and position and compatible dates, answering 200, and creates
  otherwise (`tenures.md`). Not built yet.
- Filters: `/tenures?person=<id>&position=<id>&status=`. The person and position
  filters match the tenures whose end names any record of the resource; `status`
  matches the stored value.
- A person or position is not deleted while a tenure end names one of its records.

Facts

- Territories, bodies, positions, persons and tenures carry facts (`facts.md`). Their
  writes take a `facts` block, by FtM property, of `{value, original_value, lang,
  source_url, origin, rank}`; only `value` is required and `rank` defaults to
  `unsourced`. The facts attach to the record in the path, never to `same_as`, and the
  account of the bearer token is their author.
- Properties: territory → `Territory`, body → `Organization` or `Company`, position →
  `Position`, person → `Person`, tenure → `Occupancy`. An unknown property, or one
  of FtM type entity, is 400 on `["body", "facts", "<prop>"]`. Each value is cleaned
  by its property type; one that fails is 400 on `["body", "facts", "<prop>", i]`
  and the write is rejected whole.
- The block only adds. A live fact with the same record, property, value, `lang` and
  author has its `updated_at` bumped and takes the `source_url`, `origin`, `rank` and
  `original_value` sent; anything else is a new row. A new or retired fact, or one
  whose support changed, moves the resource's `changed_at`; a bump does not.
- Single reads and write responses embed `facts`: the resource's live facts across all
  its records, by property, each with `id`, `namespace`, `key`, `value`,
  `original_value`, `lang`, `source_url`, `origin`, `rank`, `author`, `created_at` and
  `updated_at`. Lists don't embed facts.
- `GET /<resource>/r/{namespace}/{key}/facts?include_deleted=` lists one record's
  facts by property, each with `deleted_at`. `DELETE` on the same path retires that
  record's live facts. `DELETE /facts/{id}` retires one fact; an unknown ID is 404, an
  already retired fact a no-op. `POST /facts/_delete` with `{"ids": [...]}` retires
  them all; an unknown ID is 404 on `["body", "ids", i]` and nothing is retired. All
  answer 204 and need `write` on the resource of every fact they retire; one denial
  retires nothing. Any account with that permission may retire any author's fact.

Reference resources

- Body types, position types, regimes and rules carry no records. Their `code` is the
  primary key and the only address: `GET /rules/EU-AMLR-EXECUTIVE`. Lists are in code
  order.
- Writes are `PATCH /<resource>/{code}`: 201 when the code is new, 200 otherwise. They
  change only the fields given, as above.
- References between them are codes (`body_type_code`, `regime_code`, a rule's
  `position_types[].type`). A regime's `issuer` is a territory, so it is a record.
- `PATCH /rules/{code}` carries the position types the rule covers, each with a `note`.
  When given, they replace the rule's links as a whole; left out, the links stay. A
  position type named twice is 400.
- `topics` on body and position types must be FollowTheMoney topics.
- `DELETE /<resource>/{code}` answers 204. It is 400 while something still refers to
  the row: a body type with position types, a position type linked by a rule, a regime
  with rules. Deleting a rule deletes its links.
- Filters: `/rules?regime=`, `/position-types?rule=&regime=`; the regime filter on
  position types matches types linked by any rule of the regime.
- `jobs/regime_data` writes `data/types.yml` and `data/regimes/` with every field it
  owns, sending a field missing from a file as null, and deletes what the files no
  longer list.

## Open

Authentication

- JWT expiry and revocation: JWTs carry no expiry for now.

Writes

- How a record leaves a resource: a `DELETE` on the record, or only through a split.
- Person suppression, a status beside `DELETE`, gets its own design round.

Reads

- Territory list filters, which arrive with the first job that needs one (by level or
  parent are the candidates).
- Whether reads embed the parent or related resources, or only IDs.
- Whether `records` on every read stays cheap once resources carry dozens of them.
