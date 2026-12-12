---
description: Architecture of the admin UI — a section of the everypolitician.org site under /admin, behind Google IAP, calling the API as the signed-in user — and the questions still open.
date: 2026-12-12
tags: [ui, admin, nextjs, everypolitician, auth, iap, deployment]
---

# UI

The admin UI is part of the everypolitician.org site, not a separate application. Its
public pages and its admin pages show the same persons and positions; admin adds the
queues and the controls that change them. Everything admin shows and changes goes
through `/api/1`, as a job's work does. Work on it starts once cadre is deployed.

## Rules

Where it lives

- The admin pages live in the site, `site/` in this repository, a Next.js server on
  Cloud Run behind the external load balancer. They are ordinary Next routes under
  `/admin`, with dynamic segments: `/admin/positions/12`.
- Admin reuses the public site's components where they fit, and has its own
  stylesheets under `site/styles/admin`.
- Admin pages are never cached.

Access

- On the prod site, `/admin` is covered by Google IAP and the rest of the site is not;
  the load balancer's URL map sends `/admin/*` to a backend service with IAP enabled.
  The test site is behind IAP as a whole.
- IAP is not authorization. The API's roles decide what a signed-in user may do; IAP
  only decides who reaches the admin pages at all.
- The site sends the IAP assertion of each admin request to the API as the user's
  credential (`security.md`). The API has no UI-specific permission path: the user is
  an account with roles, like a job.
- Public pages call the API as the site's own read-only account.

Public pages

- The public pages move from api.opensanctions.org to this API page type by page type,
  as its coverage allows, until the site makes no calls to OpenSanctions. Admin does
  not depend on it.

Releases

- Admin ships with the site, not with the API. Like a job, it tracks the API as built,
  with no backward compatibility.

## Open

Calls

- Whether the browser calls the API or the Next server does. The site's CSP allows
  `connect-src 'self'` only, so browser calls need a CSP change and CORS on the API;
  server calls or a proxy route keep one origin.

API contract

- TypeScript types generated from `/openapi.json`, whether they are generated in the
  site's build or checked in, and what catches drift, as cadet's drift test does for
  jobs.

Deployment

- Whether two backend services can share the prod site's serverless NEG, one with IAP
  and one without, or admin needs a second Cloud Run service from the same image.

Development

- How admin runs locally without IAP: a dev account with a job secret, or something
  else.

Scope

- Which screens come first. Candidates are the alignment queue
  (`/positions?aligned=false`) and the position-page queue (`/position-pages?status=`).
- In which order the public page types move to this API, and the coverage each needs
  first.
