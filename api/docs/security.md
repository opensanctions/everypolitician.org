---
description: Authentication and authorization — accounts, bearer tokens, roles and the resource actions they permit — and the questions still open.
date: 2026-12-06
tags: [security, auth, authz, accounts, roles, jwt, iap]
---

# Security

Who may call the API and what they may do. Authentication is being built with the first
round of facts; authorization is decided here and built after it, then applied to every
existing endpoint.

## Rules

Authentication

- An account is a user or a job (`account.kind`). The caller of a request is the
  account named by its bearer token: a JWT signed with the server's secret key
  (`CADRE_SECRET_KEY`), carrying the account ID. A request without a token is anonymous.
- Routes receive the caller through dependency injection (`OptionalAccountDep`,
  `AccountDep`); logic never reads headers.
- A missing or invalid token where an account is needed is 401.
- Accounts are managed with the CLI (`cadre account create`, `cadre account token`).

Authorization

- A permission is a resource and an action. The actions are `read` and `write`; `write`
  covers every change: create, update, delete, merge.
- Facts, records, successor links and pages are subsidiary to their resource and take
  its permission: adding an alias to a person is writing the person.
- The roles:
  - `anonymous`: the caller without a token;
  - `admin`: every permission;
  - `policy-editor`: regimes, rules, body types and position types;
  - `data-editor`: persons, positions, bodies and tenures.
- The mapping from roles to permissions is a static table in its own module
  (`cadre/authz.py`), not in settings.
- An account carries an array of roles (`account.roles`); its permissions are the union
  of theirs. Roles are read from the database on each request, not from the token, so a
  change takes effect at once.
- An `Authz` object, injected like the account, knows the caller's roles and answers
  yes or no for a resource and an action. Routes ask it for plain cases; logic asks it
  where the resource is only known after a lookup, as for `DELETE /facts/{id}`.
- A denied request is 401 for an anonymous caller and 403 for an account.

## Open

Roles

- Territories: written by `policy-editor`, by `data-editor`, or by `admin` only (rigour
  territories come from `territory_base`)?
- What `anonymous` may read: everything, as today, with restrictions added per resource
  later? Which reads will be restricted, and whether whole resources or parts of one
  (facts, certain ranks).
- Job roles: do `territory_base` and `regime_data` run with the editor roles, or do jobs
  get roles of their own?

Accounts and tokens

- Token expiry and revocation: tokens carry no expiry yet.
- Google IAP: users arrive through IAP and accounts are made on first sight. How an IAP
  identity maps to an account, and which roles a new user gets.
- A CRUD API for job accounts: admin only, and whether it issues tokens.
- `account.secret` is unused with signed tokens: drop it, or give it a purpose.
