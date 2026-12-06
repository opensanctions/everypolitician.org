---
description: Technology and architecture decisions for the PEP data API, and the ones still open.
date: 2026-12-06
tags: [stack, python, fastapi, postgres, architecture]
---

# Stack

## Decided

- **Python, async.** FastAPI for the HTTP layer, SQLAlchemy for the database,
  FollowTheMoney for the entity model, pytest for tests.
- **Postgres.** One database. Reconciliation is likely to run on Postgres full-text
  search; see `reconcile.md`.
- **No UI for now.** The application is an API. A UI waits for actual use cases and is
  decided on that signal when it arrives.
- **Streaming export.** Exports stream rather than materialise.
- **Audit log on everything.** Every change names the agent and the user behind it.

## Open

- The name. `epapi` is the working name.
- Whether the audit log must support restoring earlier states.
- When a UI comes: is it everypolitician.org itself, or a separate management site such
  as manage.everypolitician.org? Login would be through IAP either way.
