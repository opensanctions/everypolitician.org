---
description: Exposure — which rules of which regimes apply to a position, a tenure or a person, and how long their data is kept. A first sketch.
date: 2026-12-06
tags: [exposure, regime, rule, retention, tenure, person, territory, logic]
---

# Exposure

A first sketch. Exposure is the answer to five questions: which rules apply to a
position, which apply to a tenure, which regimes apply to a person, and how long the
data on a tenure and on a person is kept. It is computed from what the model already
holds: a rule's levels, `min_population`, scope, `after_office_minimum` and
`max_retention`; the regime's issuer; the `position_type_rule` links; a position's type
and territory; a tenure's dates; a person's birth and death dates.

Exposure replaces zavod's `stateful/positions.py`, which gives each position a reviewed
`is_pep` flag and a period after office chosen by topic.

## Rules

PEP status

- A person is a PEP when any regime applies to them. Which regimes matter is chosen by
  the customer at query time.
- There is no `is_pep` flag, stored or reviewed. PEP status is computed from the
  regimes alone.
- Retention comes from the rules, never from topics.

Rules and territories

- A rule applies at the levels it lists.
- `min_population` constrains the territory further; in practice it applies only to
  cities. It is tested against the position's own territory.
- Scope, relative to the regime's issuer:
  - `domestic`: the territory is the issuer or lies within it, at any depth.
  - `foreign`: any territory outside the issuer.
  - `io`: a territory at the international or supranational level, such as `zz`, `un`
    and `eu`.
  - `any`: no territory constraint. This is the logic for now and likely needs fixing.

Tenures

- Undated tenures are exposed and used.

System rules

- System rules sit above every regime and discard a person who was born more than 120
  years ago with no known death date, died more than 10 years ago, or was born less than
  18 years ago.

Computation

- Exposure is computed on read, at dedicated API endpoints and in the bulk export. It is
  not stored.
- The policy part is cached by world version (`logic.md`).

## Sketch

Each question builds on the one before.

1. **Rules for a position.** A rule applies when the position's type is linked to it,
   the territory's level is in its levels, the territory's population reaches its
   `min_population`, and its scope holds. The inputs are policy data plus two keys, the
   position type and the territory, so the answer is cached on (world version, type,
   territory): many positions share few pairs.
2. **Rules for a tenure.** The rules of its position, each with a window that opens at
   the start date and closes after office.
3. **Regimes for a person.** The regimes of the rules of all their live tenures, the
   ends resolved through records; none when a system rule discards the person.
4. **Retention of a tenure.** The end date plus the longest `max_retention` of its
   rules; a null `max_retention` has no end.
5. **Retention of a person.** The latest retention of their tenures, cut short by the
   system rules.

The system rules are predicates over a person's picked dates, written with
`rigour.dates` and a shifted reference: `death is None and ended_before(birth, now -
120y)`, `ended_before(death, now - 10y)`, `not ended_before(birth, now - 18y)`.

## Open

Territories

- "Position types may have a territory or inherit that of their body": is this a
  position whose territory falls back to its body's, which would make
  `position.territory_id` optional, or a territory on the position type?

Windows and retention

- How `after_office_minimum` and `max_retention` combine: the window after office runs
  for the minimum and retention is capped by the maximum, or otherwise.
- The retention of an undated tenure, and whether a tenure without an end counts as
  current until it is marked ended.
- Whether the date signals zavod uses carry over, into status picking or into the
  window:
  - a future term end means unknown, not current, since an MP can leave early;
  - a past dissolution date on the position ends a tenure without an end date;
  - a declaration date is the last date the office is known to be held, and the window
    after office runs from it;
  - a start date more than 40 years old, with no declaration, is not exposed;
  - a past death ends the tenure, and a future death date is a data error;
  - a future end date beyond a source's coverage is distrusted.
- What scope `any` should become.

System rules

- Whether a discarded person is suppressed automatically or flagged for a human, and
  whether the reasons map onto `suppressed_reason`: `nonpep` when no rule applies,
  `expired` when every retention has passed, `dead` for the death rule.
- The 120, 10 and 18 years: constants in code, or policy data.

API and layout

- The paths and shapes of the exposure endpoints.
- Where the five questions live: the position part in `logic/world.py`, the rest in the
  tenure and person modules, or a module of its own.
