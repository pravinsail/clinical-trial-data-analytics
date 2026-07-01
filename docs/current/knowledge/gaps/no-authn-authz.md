---
type: Gap
title: No Authentication or Authorization
description: Every API endpoint is unauthenticated. The only access boundary is localhost-restricted CORS.
resource: ../../../../dashboard/app/main.py
tags: [modernization, security, identity, rbac]
timestamp: 2026-06-22T00:00:00Z
---

# No Authentication or Authorization

`app/main.py` has no auth dependency on any route. The only access control is:

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8000", "http://localhost:8000"],
    ...
)
```

CORS restricts which *browser origins* can call the API — it does nothing to stop a direct HTTP
client, and it says nothing about *who* is calling. There is no concept of a user, a role, or a
permission anywhere in the request path.

## Why this doesn't scale past one trusted operator

[single-source-governance](../patterns/single-source-governance.md) governs *what fields exist
and whether they're exposed at all* — it has no concept of *who* is asking. `column_policy.csv`'s
`exposure_status`/`sensitivity_class` model assumes one undifferentiated viewer. A real pharma org
needs more than one trust tier in the same dataset: a CRA scoped to their own sites, a sponsor
with full visibility, a vendor with neither subject- nor site-identifying fields at all. None of
that fits today's column-policy model, which has no `role` dimension.

## What to rebuild it into

- An actual identity layer (SSO/OIDC against the org's existing identity provider) in front of
  the API — not a new auth system to maintain.
- A `role` (or `audience`) column added to `column_policy.csv` so exposure can vary by caller, not
  just by field — extending the existing single-source model rather than replacing it.
- Authorization checks added at the same layer that already enforces `study_id` in
  `query_engine.py` — see [single-study-hardcoded-scope](single-study-hardcoded-scope.md), since
  caller-scoped study access and caller-scoped role access are the same kind of problem.
