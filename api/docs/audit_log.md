---
description: The audit log — one event per write call, naming the account, the resources it touched and an optional note; the decisions and the questions still open.
date: 2026-12-11
tags: [audit, history, accounts, merging, jobs, notes]
---

# Audit log

Who did what to a resource, so that a reviewer can see it and back it out by hand. Jobs
write most of the data, much of it inferred, so a reviewer needs the call, the account
behind it and, where the job gave one, its reason.

## Rules

Events

- One event per write API call that changes something: every `PATCH`, `POST /_merge`,
  `DELETE`, fact retire, successor, page write and removal decision. The bundle is the
  call: a `PATCH` of a person with `same_as` and 20 facts is one event, not 21.
- A call that changes nothing leaves no event, and its note goes with it: a repeated
  write, a merge of records on one resource, a retire of no live fact, a decision the
  person already has. Jobs re-send what they hold on every run, and an event exists only
  where the data moved, so every event can be found from a resource it changed.
- The event is written in the same transaction as the change it describes, before the
  route's single commit. A change never exists without its event, and a failed call
  leaves neither.
- The log is an application concern, not database triggers. Every write carries an
  operation, the caller and what the call did, through logic to the commit that writes
  its event. A test over the OpenAPI document holds every write route to a row that
  asserts its event, so a new route without one fails.
- The audit log records changes, not security. Reads, denied calls (401, 403) and failed
  calls go to the structured log only.
- An event names the account behind the bearer token, the database time, the action
  (the method and route within the API version), the resources it touched and the
  request body as sent.
- The body is stored whole, however large: storage is cheap, and the log serves
  compliance.
- A merge, whether explicit, by `same_as` or by a tenure fold, lists the records moved,
  from and to. There is no separate merge log.
- The resources touched are those the call changed: the one it addresses and the
  losers of its merges. Resources a call changes only by derivation, tenures repicked
  after a person merge or a reindex, are not listed. A fact bumped by a repeated claim
  is not a change.
- `cadre reprocess` writes no events: a sweep has no account behind it, so nothing in it
  can be attributed.

History

- A resource's history is the events that touched it, newest first, read at
  `/<resource>/{id}/history` or, for a coded resource, `/{code}/history`. Every event
  that touched a resource can be found from that resource, which removal depends on
  (`removal.md`).
- Histories are not combined across a merge. A tombstone's history stays readable at its
  own id. The merge event appears in both the survivor's and the loser's history, and
  that event is the link between them.
- Reading the log is admin only.

Notes

- Every write may carry an optional free-text note: why it was made, such as why two
  positions were merged, or how its values were inferred. There is one note per write,
  never one per fact. It is stored on the event and not interpreted.
- In the body the note sits in an `audit` object, `{"audit": {"note": "…"}}`, next to
  `same_as` and `facts`. A call without a body, a `DELETE` or a removal decision, sends
  it as the `note` query parameter.

Undo

- The log supports review, not restore. A change is backed out by a human or a job that
  reads the event and makes the inverse calls: retire the facts, split the merge. Undo
  is not an API feature.

## Open

Scope

- CLI account management (create, rotate, roles) has no bearer account behind it,
  unlike the account routes, which write events like any other write. Should the CLI
  write one, and under which name?

Payload

- Whether events record the ids of the facts a call added and retired, which would make
  backing out facts mechanical without storing values from before the write.
- What else the `audit` object may carry from the client later, such as a job run id.

Notes

- A length limit on the note.

History reads

- Whether there is also a log-wide listing, by account or by time, for reviewing one
  job's run.
