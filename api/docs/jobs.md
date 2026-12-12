---
description: Examples of the job types that write to the PEP data API, grouped by what they do to the data.
date: 2026-12-12
tags: [jobs, crawlers, llm, wikidata, alignment, reference-data]
---

# Jobs

A job is any program that writes to the API: a crawler, an LLM loop, a one-off script
with a human in it. Jobs hold the rules of their own task and none of the integrity
rules, which live in the API (see the principle in `spec.md`). The examples below are
real programs that exist today, grouped by what they do. Several are zavod crawlers;
how they reach the API is open in `spec.md`. Three jobs are built, in `jobs/`:
`territory_base`, `regime_data` and `mysociety_ep`; each module's docstring
says what it writes and how it runs.

## Jobs that bring facts in

- **Scheduled crawlers of structured sources.** `lt_soe_managers` reads an XLSX from the
  Lithuanian governance centre monthly. `wd_soe` walks Wikidata by SPARQL weekly, from
  bodies to the seats stated on them. `wd_categories` reads Wikipedia category
  membership. `ng_chipper_peps` reads a third-party Google Sheet daily. All emit people,
  positions and occupancies.
- **Curated imports.** `se_soe`: a person extracts the Swedish state-company annual
  report PDFs into a CSV, following a written procedure; the loader reads only the CSV.
- **LLM page inspection from a brief.** `hio_leadership` and `au_judges` are not code.
  Each is a brief: prose on who counts, and a list of subjects with seed URLs. The
  engine reads the pages and emits people and positions.
- **LLM loops with a human gate.** peploop has three lanes: office holders read from
  Wikipedia with quoted evidence, the position tree, and corporate links. Offline rule
  checks and a second model verify before anything is proposed, and the operator
  approves each batch before it is sent. It writes to Wikidata today and is being ported
  to a cadre client, its output retargeted to cadre's model; Wikidata stays a source.

## Jobs that interpret what is already in

- **Position alignment.** Aligns each position instance to a position type, from which
  exposure and topics are derived. Prototyped as a model with web search labelling
  level, role and seniority against a codebook, a second model as vetoer, and humans
  only on vetoes and undecided items.
- **Entity resolution.** An external process that writes merge decisions.
- **Vetting daemons.** Fact-check profiles.

## Jobs that build reference data

- **Territory backfill.** Lower tiers from Wikidata and GeoNames, below what rigour
  provides.
- **Agentic sessions.** Model bodies, including state-owned enterprises scattered across
  small PDFs on government sites, as well as regimes, rules, position types and body
  types.
