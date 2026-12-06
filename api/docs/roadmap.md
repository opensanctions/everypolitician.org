---
description: Sequencing for the PEP data API, including the consolidation of position management from zavod into this application.
date: 2026-12-06
tags: [roadmap, everypolitician, wikidata, zavod, positions]
---

# Roadmap

## Data

1. Import the legacy EveryPolitician data and retire the original.
2. Merge Wikidata onto it.

## Position management: one system

Today zavod holds a `position` table. Crawlers call `categorise()` at crawl time and
drop a position unless it is marked as PEP. The Wikidata shed and the
`ann_pep_positions` analyzer read the same table. Humans edit the PEP flag and the
scope and role topics on the positions page of the zavod UI, and nothing else. The
stored decision vocabulary is the FollowTheMoney topics customers filter on, which the
public roadmap promises to keep.

The goal is one system, this one. Steps:

1. This application holds positions, position types and territories. Exposure is
   derived, not stored as a flag.
2. Position classification becomes position alignment. Each position instance is aligned
   to a position type, and everything zavod's table stores today, the PEP flag and the
   topics, is derived from that alignment. zavod's position decisions are not imported.
3. zavod stops being the source of truth for positions.
4. Positions that crawlers discover for the first time reach this application.
5. The zavod UI positions page is retired, then the zavod table, once the Wikidata shed
   and the analyzer read from this application's output.

Dependency: the export must produce the existing topic tags from position types, or the
analyzer keeps doing that mapping.

## Open

- Step 3: does zavod read classifications from a snapshot synced at a cadence, or look
  them up live?
- Step 4: do crawlers write new positions through the API, or does a job pull them from
  zavod?
- Whether position instances (names, territories) are seeded from zavod's table at all.
- Monthly releases?
