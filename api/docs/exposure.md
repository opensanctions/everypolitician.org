---
description: Exposure — which rules of which regimes apply to a position, a tenure or a person, what each regime says about them over time, and how long their data is kept. The decisions and the why; the mechanics are in cadre/logic/exposure.py.
date: 2026-12-09
tags: [exposure, regime, rule, retention, tenure, person, territory, topics, logic]
---

# Exposure

Exposure is the answer to five questions: which rules apply to a position, which
apply to a tenure and what state each is in, which regimes apply to a person, and how
long the data on a tenure and on a person is kept. It is computed from what the model
already holds: a rule's levels, `min_population`, scope, `after_office_minimum` and
`max_retention`; the regime's issuer; the `position_type_rule` links; a position's
type, territory and status; a tenure's `start_date`, `ended_on` and status; a person's
birth and death dates. Topics are derived beside it, from the same policy data.

Exposure replaces zavod's `stateful/positions.py`, which gives each position a reviewed
`is_pep` flag and a period after office chosen by topic. Its consumers are the UI, the
zavod positions framework and the exporter.

## Rules

PEP status

- There is no `is_pep` flag, stored or reviewed. PEP status is computed from the
  regimes alone, and which regimes matter is chosen by the customer at query time.
- A person is a PEP under a regime when any window of theirs under that regime is
  exposed; a person whose windows are only retained is the former PEP a customer may
  still treat as one.

Regimes are tags

- Under each regime a tenure's window follows that regime's text alone. The regime
  requires PEP treatment until `ended_on` plus `after_office_minimum` and permits it
  until `ended_on` plus `max_retention`; a null in either column means no end. The
  window is `exposed` while required, `retained` while only permitted, else `lapsed`.
- No regime's window depends on another regime. Which regime makes a position
  relevant is a tag on the position; it never decides what the data holds.
- The customer's regime filter narrows a person's regimes and nothing else.

Retention

- Data retention comes from named periods only. A tenure is retained until
  `ended_on` plus the longest period any rule of its position names, whether as its
  `after_office_minimum` or its `max_retention`, whichever regime names it: a
  national rule longer than FATF's holds, and retention never ends before a
  regime's minimum has run. A null names nothing: infinite retention is off the
  table until a data protection impact assessment covers it.
- A tenure whose position no rule names a period for is never retained, held or
  not. Its tags are shown, but it keeps nobody in the export.
- A person is retained while any tenure of theirs is, cut by the system rules. The
  exporter keeps a person while they are retained and not discarded. What happens to
  a person no longer retained or discarded is in `removal.md`.
- Retention is computed over every rule and is not filterable.

Rules and territories

- A rule applies at the levels it lists.
- `min_population` constrains the territory further; in practice it applies only to
  cities. It is tested against the position's own territory.
- Scope, relative to the regime's issuer:
  - `domestic`: the territory is the issuer or lies within it, at any depth. The
    members of the European Union lie within `eu` for this purpose: rigour links them
    to `eu` by `see`, not `parent`, so the step is a constant in the exposure module
    until it is decided whether rigour carries it.
  - `foreign`: any other territory.
  - `io`: a territory at the international or supranational level, such as `zz`, `un`
    and `eu`.
  - `any`: no territory constraint. This is the logic for now and likely needs fixing.

Tenures

- Undated tenures are exposed and used.
- Exposure reads the picked columns and never the dates behind them. A tenure's end,
  for every window and for retention, is its picked `ended_on` (`tenures.md`). A
  `current` status never keeps a window open past it: a tenure known only from a
  declaration date lapses after the minimum period while its status may still read
  `current`.
- A tenure whose start date is after the day asked about has no windows and retains
  nobody.
- A tenure in a historical position has no windows and retains nobody.

System rules

- System rules sit above every regime and discard a person who died more than 10
  years ago, was born more than 120 years ago with no known death date, or was born
  less than 18 years ago. A discarded person has no regimes and is not retained. The
  three periods are constants in code.

Topics

- A position's topics are those of its position type, those of its body type, and one
  for the level of its territory: `gov.igo` at the international and supranational
  levels, `gov.national`, `gov.state` at the regional and subregional levels,
  `gov.muni` at the municipal and submunicipal levels. The body type is the position
  type's, else that of the body the position sits in, so an unaligned position in a
  typed body carries the body's topics and no rules.
- `role.pep` and `role.pep.frmr` on the person are the exporter's, from the regime
  states.

Computation

- Exposure is computed on read and not stored. The policy part is cached by world
  version (`logic.md`); the instance part reads a few picked columns per tenure.
- Every answer below the position is for a day, `as_of`, today when none is given.
- The answers are `PositionExposure`, `TenureExposure` and `PersonExposure` in
  `cadre/shapes/exposure.py`, each nesting the one below it, read at
  `/positions/{id}/exposure`, `/tenures/{id}/exposure` and
  `/persons/{id}/exposure`. The logic is `cadre/logic/exposure.py`: pure predicates
  over rules, dates and windows, cached lookups over the policy side, and the three
  readers over a connection.

## Open

Retention

- Infinite retention for rules with a null `max_retention`, once a DPIA covers it.
- A regime covering a type and level no named-retention rule covers keeps nobody;
  whether the regime data job should report such gaps.

Territories

- Overseas territories: Greenland sits under Denmark, so the chain makes it
  EU-domestic; the membership constant does not change that.
- Whether the EU step moves into rigour as a parent, or into the territory job.
- What scope `any` should become.
- "Position types may have a territory or inherit that of their body": is this a
  position whose territory falls back to its body's, which would make
  `position.territory_id` optional, or a territory on the position type?

Dates

- Two of zavod's date signals have no column to read from and stay open: a past
  dissolution date on the position ending a tenure without an end date, and a start
  date more than 40 years old with no declaration not being exposed. A dissolved body
  or position carries no date, so it cannot end a tenure.

API and export

- Record-key variants of the exposure endpoints, when a job needs them.
- The bulk export path: one pass over tenures joined to persons and positions, with
  the batched tenure reader over batches.
