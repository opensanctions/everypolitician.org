---
description: The audit log — one event per write call, naming the account, the resources it touched and an optional note; the decisions and the questions still open.
date: 2026-12-11
tags: [audit, history, accounts, merging, jobs, notes]
---

# Audit log

Who did what to a resource, so that a reviewer can see it and back it out by hand. Jobs
write most of the data, much of it inferred, so a reviewer needs the call, the account
behind it and, where the job gave one, its reason. Not built yet.

## Rules

Events

- One event per write API call: every `PATCH`, `POST /_merge`, `DELETE`, fact retire,
  successor and page write. The bundle is the call: a `PATCH` of a person with `same_as`
  and 20 facts is one event, not 21.
- The event must be written in the same transaction as the change it describes, before
  the route's single commit. A change never exists without its event, and a failed call
  leaves neither.
- The log is an application concern: routes and logic write the events, not database
  triggers. Every write route's tests assert the event it writes, since a route that
  forgets its event writes nothing and nothing else catches it.
- The audit log records changes, not security. Reads, denied calls (401, 403) and failed
  calls go to the structured log only.
- An event names the account behind the bearer token, the database time, the action
  (the route), the resources it touched (type and id) and the request body as sent.
- The body is stored whole, however large: storage is cheap, and the log serves
  compliance.
- A merge, an attach by `same_as` or a split also lists the records moved, from and to.
  There is no separate merge log.
- `cadre reprocess` writes no events: a sweep has no account behind it, so nothing in it
  can be attributed.

History

- A resource's history is the events that touched it, newest first. Every event that
  touched a resource can be found from that resource, which removal depends on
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
  `same_as` and `facts`. A call without a body, such as a `DELETE` or a retire by id,
  sends it as a request header.

Undo

- The log supports review, not restore. A change is backed out by a human or a job that
  reads the event and makes the inverse calls: retire the facts, split the merge. Undo
  is not an API feature.

## Open

Scope

- CLI account management (create, rotate, roles) has no bearer account behind it.
  Should it write an event, and under which name?
- Side effects inside a call, such as tenures folded or repicked after a person merge.
  Should their resources be listed as touched, so the change shows in their history?

Payload

- The `audit` object as a pass-through: the route hands it to logic, logic adds what it
  did (fact ids added and retired, resources affected, records moved), and the event is
  written from it before the commit. Is this the mechanism, and which of those items
  does it collect? Recording fact ids would make backing out facts mechanical without
  storing values from before the write.

Notes

- The header's name, and which wins when the body and the header both carry a note.
- A length limit on the note.
- What else the `audit` object may carry from the client later, such as a job run id.

History reads

- Endpoint shape, e.g. `GET /<resource>/{id}/history`, and paging.
- Whether there is also a log-wide listing, by account or by time, for reviewing one
  job's run.
