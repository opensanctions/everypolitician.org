---
description: Removal — the states in which cadre stops processing a person's data because the legal justification for it has ended or is contested.
date: 2026-12-11
tags: [removal, data-protection, gdpr, retention, person, exposure, status, tenure]
---

# Removal

Cadre does not remove data of its own accord. A person's data is processed because their
exposure justifies it; removal happens when that justification runs out, is overridden
by the person's claim, or is in dispute. Each case is a state of the person, set by a
different cause and lifted by a different event. Removal never blocks a person
permanently: whatever their state, cadre still learns when they take a new office.

## States

Retention lapse

- The person has no regime exposure any more: every tenure is past what its rules
  retain, or a system rule discards the person.
- The cause is computed from what cadre holds, not decided by anyone.
- After a grace period, the person's profile is slimmed to what is essentially a
  tombstone.
- The state ends when the person becomes exposed again.

Objection or erasure

- The person has made a successful claim under the GDPR, an objection (Art. 21) or a
  request for erasure (Art. 17), and cadre must stop processing data about them.
- The cause is a decision, taken by a human on the person's claim.
- Cadre must remember not to process the person's data again.
- The state ends only on a re-assessment, which a change in the person's exposure
  justifies.

Restriction

- The person contests the accuracy of their data, or has objected and the objection
  is not yet decided (Art. 18). The data is kept but not used.
- The cause is a decision, taken by a human when the dispute is raised.
- The state is temporary: it ends when the dispute is resolved, into the person's
  normal state or into objection or erasure.

## Rules

Status

- A person's `status` is `active`, `lapsed`, `restricted` or `suppressed`. `lapsed` is
  the retention lapse, `suppressed` the objection or erasure.
- `active` and `lapsed` are computed from the person's tenures and the system rules:
  a person is lapsed once nothing retains them. The column is a denormalisation for
  ease of access; since lapse moves with time and with policy, without any write to
  the person, a sweep keeps it current.
- `restricted` and `suppressed` are decisions, set and lifted by a human, and outrank
  the computed value: the sweep never overwrites them. When a decision is lifted, the
  person takes the computed value at once.
- Only admin sets or lifts a decision; jobs never do.
- `person` stores the status and nothing else about a decision. Who decided, when and
  why is the decision's audit event, its note the reason (`audit_log.md`). The note
  carries no personal data, so that scrubbing the person's events keeps the record of
  the decision.
- A merge involving a restricted or suppressed person is refused: it would move
  records, and the facts on them, into or out of a person a human has decided about.
- So is deleting one: it frees the records, and the next import would recreate the
  person as if nothing had been decided.

Tenures

- Tenures, with the facts that date them, are kept in every state and can always be
  written. They are what exposure is computed from, so a new office lands on the
  person's records and is seen whatever the person's state.
- Keeping them is the minimum needed to know that a person is out and to notice when
  they come back.

Continuity

- Continuity is a side effect of records: the person row and its records survive
  every state, so a job that writes by a known key reaches the same person. A job
  that brings the person under a new key creates a new person.

Lapse

- A person who has been lapsed for six months, the grace period, is slimmed.
- Slimming deletes the person's facts and label. Deletion is hard: retiring keeps the
  row and would keep the data. Records and tenures stay, and so do the
  person's life dates at full precision, since the system rules and the tenures' ends
  read them: a year reads as its last day, so a coarsened date would move the cutoff
  later and bring a lapsed person back as active.
- A lapsed person accepts writes. A new tenure that retains them makes them active
  again, and jobs repopulate their facts.
- Jobs that keep sending a removed person's facts store them until the next sweep
  deletes them again. The churn is accepted: nothing of a lapsed person is exported,
  and the data lives no longer than one sweep interval.

Suppression

- Suppression slims the person at once and refuses any write to the person
  afterwards. Records and tenures stay.
- A new tenure that would expose the person flags them for re-assessment; they stay
  suppressed until a human lifts the decision.

Restriction

- A restricted person accepts writes, and their data is kept but not used. Their
  facts cannot be retired.
- Callers who may not decide about a restricted person see only their id, status and
  records: no label, life dates, facts or exposure, no place in lists or reconcile.
- The sweep skips a restricted person: restriction can exist to stop the data being
  erased.

## Open

Restriction

- Tenures naming a restricted person stay readable, with the person's record key and
  the tenure's dates. Whether they are withheld too.

Audit log

- What removal does to the audit log events that touched the person (`audit_log.md`).
  One candidate: null each event's request body, which carries the personal data, while
  the event itself stays, so who changed what remains visible.
