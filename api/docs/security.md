---
description: Authentication and authorization — accounts, job secrets, IAP sign-in, roles and the resource actions they permit — and the questions still open.
date: 2026-12-12
tags: [security, auth, authz, accounts, roles, iap]
---

# Security

Who may call the API and what they may do. Every call needs an account, and every
endpoint checks the caller's permission on its resource.

## Rules

Authentication

- An account is a user or a job. A job sends its secret, which is shown once and then
  only rotated. A user signs in through Google IAP on an EveryPolitician site, which
  forwards the IAP assertion of each request. cadre issues no tokens of its own.
- The assertion's audience is a site backend, not the API, so whoever holds one acts as
  its user until it expires, minutes after IAP issued it. That exposure is accepted.
- A user maps to an account by email, so an admin can provision a user before they
  sign in. A new user becomes admin while no account holds it, so that someone can
  grant the rest, and `data-viewer` otherwise.
- Accounts are disabled, never deleted: they author the audit log. A disabled account's
  credentials are refused, and signing in does not bring it back.
- Each site renders its public pages as its own job account, holding `data-viewer`.

Authorization

- A permission is a whole resource and an action; roles never cover part of a resource
  (some facts, certain ranks). The actions are `read`, `write` (every change: create,
  update, delete, merge) and `remove`, which sets or lifts a removal decision on a
  person (`removal.md`).
- Facts, records, successor links and pages are subsidiary to their resource and take
  its permission: adding an alias to a person is writing the person.
- The roles:
  - `data-viewer`: reads every resource except accounts and the audit log;
  - `admin`: every permission;
  - `policy-editor`: writes territories, regimes, rules, body types and position types;
  - `data-editor`: writes persons, positions, bodies and tenures. No territories, coded
    or not: a carve-out for the finer units was assumed, not needed.
- The editor roles only write, so that reading stays one role to grant or withhold. A
  job that reads, as every reconciling job does, holds `data-viewer` beside its editor
  role.
- Roles exist only in code (`cadre/authz.py`), with no roles table and nothing in
  settings. An account's permissions are the union of its roles', read on each request,
  so a change takes effect at once.
- A caller without an account may do nothing, a rule a test over the OpenAPI document
  holds for routes added later.

Account management

- Admin manages accounts through the API, and those calls leave audit events like any
  other write. Operators have the same through the CLI.
- No change may leave the API without an enabled admin, or nobody could manage accounts.
- Every account reads itself at `/me`, so the site can shape the admin pages to the
  signed-in user.

## Open

Roles

- `include_deleted` shows retired facts to every reader. Revisit with removal
  (`removal.md`) and fact state.
- The fact retire routes look facts up before checking an account's permission, so an
  editor without `data-viewer` learns from 404 against 403 whether a fact id exists.
  Every editor holds `data-viewer` today by convention, not by rule; if that changes,
  these routes must deny before the lookup.

Deployment

- Rate limiting: both deployments are on public hostnames.

Accounts

- Whether a user account may hold a secret (`ui.md`, Development).
