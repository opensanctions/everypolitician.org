---
description: Tenures — one per term, identified by their ends and dates rather than by text, folded at write time, with date columns picked from facts.
date: 2026-12-06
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
  keys, with compatible dates.
- Dates are compatible when none contradicts: each of start, end, term start and term
  end is missing on one side or agrees at the coarser precision given. A `start_date`
  of 2011 against a `term_start` of 2011-04-23 is compatible. A real contradiction
  blocks the fold and the merge.
- The fold happens in the write. A tenure write with an unknown key looks for
  candidates. Exactly one: the key attaches to it and the write updates it. None: a new
  tenure. Several: a new tenure, and the duplicates wait for a merge job or a human.
  This is the one place the application decides identity itself; the exception to
  "resolution is a job" holds because the rule is structural, not a judgement.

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

- Auto-merging on write: beyond folding a write with an unknown key, does a write to a
  known tenure merge it with the live tenures whose person, position and dates now
  match? For example, when a new end date makes two tenures compatible, or a person
  merge brings two tenures onto one pair.
- Undated tenures: fold into the one dated tenure of the same pair, or never fold
  without a date. Leaning to fold; to be explored.
- A source with one tenure spanning several terms, Wikidata's 2005 to 2021 against four
  per-term rows: a parent of the terms, split by their boundaries, or a tenure of its
  own flagged as overlapping.
- Negative decisions: what stops the next write from re-folding two tenures a human
  split.

Merge

- Whether a merged tenure keeps every end its losers named, so a later person split
  takes the right tenures along, or the audit log is enough.
- What the merge checks beyond the structural match.
