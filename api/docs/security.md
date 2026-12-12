---
description: Authentication and authorization — accounts, bearer tokens, roles and the resource actions they permit — and the questions still open.
date: 2026-12-08
tags: [security, auth, authz, accounts, roles, jwt, iap]
---

# Security

Who may call the API and what they may do. Authentication and authorization are both
built: every endpoint checks the caller's permission on its resource.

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
- Routes receive the caller through dependency injection; logic never reads headers.
- A missing or invalid token where an account is needed is 401.
- Accounts are managed with the CLI: `cadre account create` prints a new account's
  secret once, `cadre account rotate` replaces it, `cadre account roles` replaces its
  roles.

Authorization

- A permission is a whole resource and an action; roles never cover part of a resource
  (some facts, certain ranks). The actions are `read`, `write` and `remove`; `write`
  covers every change: create, update, delete, merge. `remove` sets or lifts a
  removal decision on a person (`removal.md`), and only `admin` holds it.
- Facts, records, successor links and pages are subsidiary to their resource and take
  its permission: adding an alias to a person is writing the person.
- The roles:
  - `anonymous`: the caller without a token; reads every resource except accounts. It
    is not a role an account can hold;
  - `visitor`: the same reads as anonymous today, for an account that holds nothing
    more. When some reads close to anonymous callers later, a signed-in visitor keeps
    them;
  - `admin`: every permission;
  - `policy-editor`: territories, regimes, rules, body types and position types;
  - `data-editor`: persons, positions, bodies and tenures. No territories, coded or
    not: a carve-out for the finer units was assumed, not needed.
- Jobs run with the editor roles: `territory_base` and `regime_data` as
  `policy-editor`, as would a crawler of GeoNames or Wikidata territories; a crawler
  of people and positions as `data-editor`.
- Roles exist only in code: the mapping from role to permissions is hard-coded in its
  own module (`cadre/authz.py`), not in settings, and there is no roles table.
- An account carries its roles as slugs in a text array (`account.roles`, e.g.
  `["data-editor"]`); its permissions are the union of theirs and anonymous's. Every
  account holds at least one role, which the database enforces; `cadre account create`
  gives `visitor` unless told otherwise. Roles are read from the
  database on each request, not from the token, so a change takes effect at once.
- Routes check the permission of their resource; logic checks it where the resource is
  only known after a lookup, as when retiring a fact by id (`cadre/authz.py`). Every
  write route refuses an anonymous caller before any lookup, which a test over the
  OpenAPI document holds for routes added later.
- Restricted persons are withheld from callers without `remove` (`removal.md`).
- A denied request is 401 for an anonymous caller and 403 for an account.
- The secret key signs and verifies JWTs only when it is at least 32 characters long;
  a shorter or missing key refuses every JWT, and the server warns at startup.

## Open

Roles

- Which resources will later be closed to anonymous reads beyond accounts.
- `include_deleted` shows retired facts to anonymous readers. Revisit with removal
  (`removal.md`) and fact state.
- The fact retire routes look facts up before checking an account's permission, so an
  unknown ID is 404 even for an account that may not write. That reveals nothing while
  facts are public; if facts close to some readers, these routes must deny before the
  lookup.

Deployment

- CORS and rate limiting, once a browser client or a public deployment exists.

Accounts and tokens

- JWT expiry and revocation: JWTs carry no expiry yet.
- Google IAP: users arrive through IAP and accounts are made on first sight, as
  visitors. Whether the API accepts the IAP assertion, forwarded by the site in
  `x-goog-iap-jwt-assertion`, as a standard credential next to job secrets, rather
  than exchanging it for a JWT at an endpoint. If so:
  - whether user JWTs and `CADRE_SECRET_KEY` go, since nothing would issue them;
  - the assertion's audience is the site's `/admin` backend, not the API, so the API
    trusts assertions for that one audience, and whoever holds one acts as its user
    until it expires;
  - whether an identity maps to an account by email (`account.email` is unique) or by
    IAP's stable subject;
  - verifying ES256 needs `cryptography` and a cached fetch of Google's public keys.
- A CRUD API for job accounts: admin only, and whether it issues tokens.
