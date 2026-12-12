---
description: Architecture of the admin UI — a section of the everypolitician.org Next.js site under /admin, behind Google IAP, calling the API as the signed-in user — and the questions still open.
date: 2026-12-12
tags: [ui, admin, nextjs, everypolitician, auth, iap, deployment]
---

# UI

The admin UI is part of the everypolitician.org site, not a separate application. Its
public pages and its admin pages show the same persons and positions; admin adds the
queues and the controls that change them. Everything admin shows and changes goes
through `/api/1`, as a job's work does.

## Rules

Where it lives

- The admin pages live in the everypolitician.org repository, a Next.js server that
  already runs on Cloud Run behind the external load balancer. They are ordinary Next
  routes under `/admin`, with dynamic segments: `/admin/positions/12`.
- Admin reuses the public site's components; this repository holds no UI code.

Access

- `/admin` is covered by Google IAP; the rest of the site is not. The load balancer's
  URL map sends `/admin/*` to a backend service with IAP enabled.
- IAP is not authorization. The API's roles decide what a signed-in user may do; IAP
  only decides who reaches the admin pages at all.
- The site sends the IAP assertion of each admin request to the API as the user's
  credential. The API has no UI-specific permission path: the user is an account with
  roles, like a job.

Releases

- Admin ships with the site, not with the API. Like a job, it tracks the API as built,
  with no backward compatibility.

## Open

Auth

- Whether the API accepts IAP assertions as a standard credential, verified against
  Google's keys, or through an endpoint that exchanges them for its own token
  (`security.md`).

Caching

- How admin pages, and anything rendered for a signed-in user, are kept out of the
  site's shared Redis cache, so no page rendered with restricted persons or admin state
  is served to the public. Enforced by route structure rather than per page.

Calls

- Whether the browser calls the API or the Next server does. The site's CSP allows
  `connect-src 'self'` only, so browser calls need a CSP change and CORS on the API;
  server calls or a proxy route keep one origin.

API contract

- TypeScript types generated from `/openapi.json`, whether they are generated in the
  site's build or checked in, and what catches drift, as cadet's drift test does for
  jobs.

Deployment

- Whether two backend services can share the site's serverless NEG, one with IAP and
  one without, or admin needs a second Cloud Run service from the same image.

Development

- How admin runs locally without IAP: a dev account with a job secret, or something
  else.

Scope

- Which screens come first. Candidates are the alignment queue
  (`/positions?aligned=false`) and the position-page queue (`/position-pages?status=`).
- When the public pages read from this API instead of api.opensanctions.org. Admin does
  not depend on it.
