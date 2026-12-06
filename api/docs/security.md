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
  account its bearer token names; a request without a token is anonymous. There are two
  kinds of token, both sent as `Authorization: Bearer`:
  - a job's secret, `cadre_` and a random string, issued by the CLI and stored only as
    a SHA-256 hash in `account.secret`, so it is shown once and then only rotated;
  - a user's JWT, signed with the server's secret key (`CADRE_SECRET_KEY`) and carrying
    the account ID, issued by a Google IAP endpoint that is not built yet. The API
    verifies JWTs now so that endpoint only has to issue them.
- Routes receive the caller through dependency injection (`OptionalAccountDep`,
  `AccountDep`); logic never reads headers.
- A missing or invalid token where an account is needed is 401.
- Accounts are managed with the CLI: `cadre account create` prints a new account's
  secret once, `cadre account rotate` replaces it.

Authorization

- A permission is a whole resource and an action; roles never cover part of a resource
  (some facts, certain ranks). The actions are `read` and `write`; `write` covers every
  change: create, update, delete, merge.
- Facts, records, successor links and pages are subsidiary to their resource and take
  its permission: adding an alias to a person is writing the person.
- The roles:
  - `anonymous`: the caller without a token; reads every resource except accounts;
  - `admin`: every permission;
  - `policy-editor`: territories, regimes, rules, body types and position types;
  - `data-editor`: persons, positions, bodies and tenures.
- Jobs run with the editor roles: `territory_base` and `regime_data` as
  `policy-editor`, a crawler of people and positions as `data-editor`.
- Roles exist only in code: the mapping from role to permissions is hard-coded in its
  own module (`cadre/authz.py`), not in settings, and there is no roles table.
- An account carries its roles as slugs in a text array (`account.roles`, e.g.
  `["data-editor"]`); its permissions are the union of theirs. Roles are read from the
  database on each request, not from the token, so a change takes effect at once.
- An `Authz` object, injected like the account, knows the caller's roles and answers
  yes or no for a resource and an action. Routes ask it for plain cases; logic asks it
  where the resource is only known after a lookup, as for `DELETE /facts/{id}`.
- A denied request is 401 for an anonymous caller and 403 for an account.

## Open

Roles

- Which resources will later be closed to anonymous reads beyond accounts.

Accounts and tokens

- JWT expiry and revocation: JWTs carry no expiry yet.
- Google IAP: users arrive through IAP and accounts are made on first sight. How an IAP
  identity maps to an account, and which roles a new user gets.
- A CRUD API for job accounts: admin only, and whether it issues tokens.
