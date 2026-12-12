---
description: Authentication and authorization — accounts, bearer tokens, roles and the resource actions they permit — and the questions still open.
date: 2026-12-12
tags: [security, auth, authz, accounts, roles, jwt, iap]
---

# Security

Who may call the API and what they may do. Authentication and authorization are both
built: every endpoint checks the caller's permission on its resource. Not built yet:
IAP assertions as a credential, and closing reads to anonymous callers.

## Rules

Authentication

- An account is a user or a job (`account.kind`). The caller of a request is the
  account its bearer token names; a request without a token is anonymous. There are two
  kinds of token, both sent as `Authorization: Bearer`:
  - a job's secret, `cadre_` and a random string, issued by the CLI and stored only as
    a SHA-256 hash in `account.secret`, so it is shown once and then only rotated;
  - a user's JWT, signed with the server's secret key (`CADRE_SECRET_KEY`) and carrying
    the account ID. The API verifies JWTs, but nothing issues them.
- Users sign in through Google IAP on the everypolitician.org sites. The site forwards
  the IAP assertion of each request (`x-goog-iap-jwt-assertion`) and the API accepts it
  as a credential next to job secrets, verified against Google's keys for the audiences
  of the EP test and prod site backends. The audience is a site backend, not the API, so
  whoever holds an assertion acts as its user until it expires. A user seen for the
  first time gets an account, as a visitor. Not built; verifying ES256 needs
  `cryptography` and a cached fetch of Google's public keys.
- Each site has its own read-only account, holding `visitor`, for rendering public
  pages.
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
  - `anonymous`: the caller without a token. It will read nothing; until that is
    built it reads every resource except accounts. It is not a role an account can
    hold;
  - `visitor`: reads every resource except accounts, for an account that holds nothing
    more;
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

- `include_deleted` shows retired facts to every reader. Revisit with removal
  (`removal.md`) and fact state.
- The fact retire routes look facts up before checking an account's permission, so an
  unknown ID is 404 even for an account that may not write. That reveals nothing while
  every account may read facts; if facts close to some readers, these routes must deny
  before the lookup.

Deployment

- CORS and rate limiting: both deployments are on public hostnames.

Accounts and tokens

- JWT expiry and revocation: JWTs carry no expiry yet.
- Whether user JWTs and `CADRE_SECRET_KEY` go, since nothing issues them.
- Whether an IAP identity maps to an account by email (`account.email` is unique) or by
  IAP's stable subject.
- A CRUD API for job accounts: admin only, and whether it issues tokens.
