---
description: Architecture of the admin UI — a static Next.js export served by the API application under /admin, using the API as a client with a minted key — and the questions still open.
date: 2026-12-08
tags: [ui, admin, nextjs, static-export, auth, deployment]
---

# UI

The admin UI is a client-side application over the API. It has no server of its own:
everything it shows and changes goes through `/api/1`, as a job's work does.

## Rules

Build

- Next.js with `output: 'export'`. `next build` writes static files; nothing of Next
  runs on the server.
- The source lives in `ui/` in this repository, with its own `package.json`.

Serving

- The API application serves the build under `/admin`; Next's `basePath` is `/admin`.
  `/api/1`, `/docs` and `/openapi.json` are untouched, and an unknown API path is still
  404.
- The mount is a `StaticFiles` subclass that answers a missing file with the UI's
  `index.html`, so a reload or a deep link lands in the application.

Routing

- One catch-all page, `app/[[...slug]]/page.tsx`, exported for the empty slug only. It
  renders a client-side router, which owns every path under `/admin`:
  `/admin/positions/12`. A static export cannot serve dynamic segments it did not build,
  so Next's file routing is not used for resources.

Auth

- The UI is an API client like any job. It signs the user in through the IAP endpoint
  of `security.md`, not built yet, and sends the JWT on every call; the account's roles
  decide what it may do. The API has no UI-specific authentication path.
- UI and API share an origin, so there is no CORS in production.

Deployment

- The Dockerfile gains a Node build stage that runs `next build`; its output is copied
  into the Python image. UI and API ship together, as one rolling release.

## Open

Routing

- Which client router: React Router or TanStack Router.

API contract

- TypeScript types generated from `/openapi.json`, and whether they are generated in
  the build or checked in.

Auth

- How long a UI JWT lives and where the browser holds it: memory or sessionStorage.
- Which roles a user signed in through IAP holds.
- How the audit log, once built, names the user behind a UI call.

Development

- `next dev` against a local API: CORS enabled in development only, or a proxy.
- Whether the application mounts `/admin` only when a build exists, so API work and
  tests run without Node.

Gate

- Whether `make check` and CI cover the UI (lint, typecheck, build), or the UI has its
  own target.

Scope

- Which screens come first. Candidates are the alignment queue
  (`/positions?aligned=false`) and the position-page queue (`/position-pages?status=`).
- Components and styling.
- Whether a public site, such as everypolitician.org, is a separate application from
  this one.
