---
description: Why a PEP data application exists, where it sits between EveryPolitician's collection and OpenSanctions, and which business needs drive it. Not what it does.
date: 2026-12-12
tags: [pep, background, lifecycle, amlr, zavod]
---

# Background

## The problem

Sanctions data is close to solved: governments publish consolidated, machine-readable
lists designed to be crawled. PEP data is not. Whether someone is a politically exposed
person is inferred from the office they hold, and office-holding is documented across
thousands of fragmented sources: parliament sites, gazettes, governance pages, asset
declarations, local government directories. No provider can claim completeness. The
incumbents close the gap with analyst teams of several hundred people and methods they do
not show.

## The bet

No analyst team. The question this application explores is whether a large number of
API-bound LLM processes can add up to the same analytical depth as an analyst team.

The constraints that come with that bet: automation and official sources, every fact
attributable to where it came from, and explicit statements of what is not covered.

## Offices, not people

The unit of work is the position, not the name. We track offices and who holds them,
rather than collecting lists of people.

## Regimes are the benchmark

PEP status is decided against regimes: the EU AMLR, the FATF recommendations and national
rulebooks, each mapped rule by rule onto position types and territories. That mapping does
two things. It decides whether a position is exposed and under which clause. And it
defines the positions a regime expects to exist in each territory, which makes coverage
measurable: expected positions against positions with a known current holder.

FATF plus our own methodology is the floor. We publish at least what it covers, whatever a
national rule says. Other regimes are tags on top that say which rule makes a position
relevant.

## The business clock

The EU AMLR applies from 10 July 2027. It makes coverage a checkable claim per Member
State and pushes the expected scope down into regional and local positions. The target for
the first half of 2027 is a first pass at non-elected positions: appointed national
officials, boards and management of state-controlled enterprises, and senior officials of
international organisations, EU first.

Independent testing gives a dated outside view of coverage: an EU-27 baseline in December
2026, then quarterly retests through 2027. Its gap tables are an input for ranking what to
cover next.

## Why not zavod

zavod is a functional architecture: no central database state, a flow of entity
statements from source to data product. That fits sanctions lists. For PEP data it runs
into four limits:

- Cross-verification between sources is limited, because nothing holds state across
  sources.
- One-off imports, such as a list of state-owned enterprises, are costly to do as
  crawlers.
- Retention diverges from publication. Sources publish office-holders while they are in
  office; we want to keep them for years after they leave.
- The set of PEP sources worth a maintained crawler is exhausted. Parliaments and asset
  declarations are done this way. What remains is a long tail of small sources gathered
  ad hoc.

## Where it sits

The application is EveryPolitician's system of record for PEP data. Collection sits
outside it and writes in through an API: Wikidata imports, parliament crawlers, position
pages and tenure extraction, and agentic sessions that build reference data.

Downstream, everypolitician.org is the application's public face, and OpenSanctions is a
consumer. Its export becomes the source of the OpenSanctions `everypolitician` dataset,
first in place of mySociety's legislators, then subsuming OpenSanctions' Wikidata PEP
sources. zavod reads position classification and exposure from the application rather
than deciding them itself. Contributions back to Wikidata become pull rather than push:
the Wikidata community picks facts it wants to promote.

## Phasing

Some scope is deferred on feasibility, not excluded: companies controlled by regional or
local government, and research into family and associate networks beyond what sources
name. No analyst team is the standing constraint, not a phase.
