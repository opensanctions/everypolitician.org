---
description: Tenures — one per term, identified by their ends and dates rather than by text, folded at write time and in reprocess under a strict month rule, with date columns and the end they count from picked from facts.
date: 2026-12-08
tags: [tenures, identity, merging, facts, succession, occupancy]
---

# Tenures

A tenure is one person holding one position for one term, the Occupancy of the export.
It is a resource of its own with records per source, and the resource where duplicates
pile up: the same term arrives from Wikidata, a parliament crawler and EveryPolitician,
each under a key of its own that no other job can know. A tenure cannot be folded by
`same_as` the way a person with a QID is, so its identity is decided here, by structure.

## Rules

One per term

- A person who holds a position over several terms has one tenure per term, each with
  its own records.

Ends

- A tenure names its person and position as records, resolved to resources on every
  read (`identity.md`). A merge that moves the records moves the tenure with no update.

Identity

- Tenures are not reconciled by text and do not use the full-text index of
  `reconcile.md`. A candidate for a tenure is a live tenure whose person and position
  resolve to the same resources, compared on the resolved IDs and never on the stored
  keys.
- Two tenures of one pair are one term when no same-named date contradicts, and their
  starts or their ends agree at month precision on both sides: nobody starts or leaves
  one job twice in a month. A start is the start date or the term start, an end the end
  date or the term end, and either agrees across sources; a year-only value agrees with
  nothing; the declaration date takes no part. A tenure without dates is never anyone's
  term. Exposure does not depend on term fidelity, so a missed fold costs two
  Occupancies in the export and nothing else. The rule is `same_term` in
  `cadre/logic/tenure.py`.
- The rule is not transitive, so a tenure matching two others that contradict each
  other is ambiguous. Only a match that is unambiguous from both sides folds; the rest
  waits for a human or a job.
- The strict rule governs automation only. An explicit merge, by `same_as` or the
  merge route, is refused only on a contradiction, so a person or a job may merge 2011
  against 2011-04-23 on their own judgement.
- The fold happens in the write. A tenure write with an unknown key creates the tenure
  and then folds it into its one match among the live tenures of the pair; a write to
  a known key never folds. This is the one place the application decides identity
  itself; the exception to "resolution is a job" holds because the rule is structural,
  not a judgement.
- A person or position merge brings the tenures of two sources onto one pair, and
  nothing re-examines them in the merge. `cadre reprocess` sweeps every pair with
  several live tenures and folds under the same rule.

Dates

- `startDate`, `endDate` and the term and declaration dates are Occupancy facts. The
  date columns are picked from them (`facts.md`): a start column takes the earliest of
  the most precise values and an end column the latest (`cadre/logic/dates.py`).
- `status` is picked too: the dates move `unknown` to `current` or `ended` where they
  tell, and `current` and `ended` into each other, but never back to `unknown`; only
  an explicit write sets `unknown`. Exposure uses tenures with or without dates
  (`exposure.md`).
- A past death of the person holding the tenure makes its status `ended`, whatever its
  dates say. The death date is the person's picked `death_date`, the earliest of the
  most precise `deathDate` facts; one still to come is ignored. A person write or
  merge that moves the death date repicks the person's live tenures.
- `ended_on` is the date a tenure counts as over from, for retention: the end date,
  else the term end, else the declaration date, the first of these that is set; a
  past death of the holder replaces it when earlier. It is null when nothing is set
  or the chosen date is still to come, so a future date never reaches exposure. A
  declaration date only says the office was held then, so an `ended_on` taken from
  it does not end the status.
- A status or `ended_on` the clock moves on, an end date or a death that passes after
  the last write, is caught by `cadre reprocess`, which repicks both on every live
  tenure. An ended tenure is not revived by time alone.

Succession

- `position_successor` is a temporal statement: position A replaced position B at a
  point in time. That it also keeps the two from being merged is a consequence, not
  its meaning.

Merge

- A tenure merge is the merge of `identity.md`: records move to the survivor, the loser
  is tombstoned with `merged_into_id`; once the audit log exists, one entry lists the
  records moved.

## Open

Folding

- Negative decisions: the sweep re-folds any two live tenures of a pair that still
  match, so a split a human made holds only while the dates keep the halves apart.
  Whether a block list written on split is needed, or the split must change dates.
- Contradiction after the fold: an open tenure folds into a dated one on the start
  alone, and an end that arrives later on the open side is picked as the latest, so the
  contradiction is invisible. Whether picking should notice that a tenure's own records
  contradict, and what it does then.
- A source with one tenure spanning several terms, Wikidata's 2005 to 2021 against four
  per-term rows, stays a tenure of its own under the rule. Whether it becomes a parent
  of the terms, split by their boundaries, or is flagged as overlapping.

Merge

- Whether a merged tenure keeps every end its losers named, so a later person split
  takes the right tenures along, or the audit log is enough.
- What the merge checks beyond the structural match. Nothing today.
