---
description: Tenures — one per term, identified by their ends and dates rather than by text, folded at write time and in reprocess under a strict month rule, with date columns picked from facts.
date: 2026-12-07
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
  one job twice in a month. The other pair agrees too, or is missing on one side. A
  tenure without dates is never anyone's term. Exposure does not depend on term
  fidelity, so a missed fold costs two Occupancies in the export and nothing else.
- A start is the `start_date` or the `term_start`, an end the `end_date` or the
  `term_end`, and either agrees across: a crawler's start date against another
  source's term start. Contradiction is checked per same-named column, and any
  contradiction blocks. A year-only value agrees with nothing and contradicts what it
  does not prefix. The declaration date takes no part.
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
  date columns are picked from them (`facts.md`): rank only excludes deprecated
  values, it is not an order of trust. Tenure dates are the first picked columns.
- Where several values remain, a start column takes the earliest of the most precise
  values and an end column the latest: 2021 beside 2021-12-08 gives 2021-12-08, and
  2019-05 beside both gives 2019-05.
- `status` is picked too: `unknown` is overwritten with `current` or `ended` when the
  dates allow it, and `current` and `ended` may turn into each other but never back to
  `unknown` (`logic.md`). Exposure uses tenures with or without dates
  (`exposure.md`).
- A past death of the person holding the tenure makes its status `ended`, whatever its
  dates say. The death date is the earliest of the most precise `deathDate` facts of
  the person; one still to come is ignored.
- A status the clock moves on, an end date or a death that passes after the last
  write, is refreshed by `cadre reprocess`.

Succession

- `position_successor` is a temporal statement: position A replaced position B at a
  point in time. That it also keeps the two from being merged is a consequence, not
  its meaning.

Merge

- A tenure merge is the merge of `identity.md`: records move to the survivor, the loser
  is tombstoned with `merged_into_id`, one audit entry lists the records moved.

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
