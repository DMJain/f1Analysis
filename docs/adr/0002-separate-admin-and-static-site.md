# 2. Admin and public site are separate apps; publishing is a static JSON export

Date: 2026-11-29 · Status: accepted

## Context

The admin runs AI, reads local databases and holds unreviewed drafts. It must never be reachable online. The public site only needs to show finished, approved analyses.

## Decision

Two apps in one repo. `admin/` is a local Next.js app with a Python FastAPI pipeline and SQLite. `site/` is a Next.js static export with no server, no database and no admin code. Publish writes JSON for published versions into the site's data folder. The site is then rebuilt and deployed.

## Consequences

- Admin code and draft data physically can't ship with the site.
- Every change to the site's data needs a rebuild and deploy.
- The JSON export format is the contract between the two apps.
