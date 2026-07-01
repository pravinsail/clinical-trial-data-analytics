---
type: Gap
title: Session Export Not Isolated
description: GET /api/chat/session-export takes a client-supplied session_id with no check that the caller owns that session — this is already true today, not a future risk.
resource: ../../../../dashboard/app/main.py
tags: [security, privacy, immediate-finding]
timestamp: 2026-06-22T00:00:00Z
---

# Session Export Not Isolated

```python
@app.get("/api/chat/session-export")
async def session_export(session_id: str = Query(..., max_length=100)):
    return audit.get_session_log(session_id)
```

`session_id` is generated client-side in `sessionStorage` (`frontend/app.js`) and never validated
server-side against any caller identity — because there is no caller identity (see
[no-authn-authz](no-authn-authz.md)). Anyone who can reach this endpoint and supply *any*
session_id string gets back that session's full logged history, including, per
[append-only-audit-trail](../patterns/append-only-audit-trail.md), the full `response_text` of
every answer in it.

## Why this is flagged separately from "no auth"

This isn't a downstream consequence of missing auth that only matters once a second user shows
up — on a shared network today (not localhost-only), this is already a live cross-session read
primitive: session IDs are client-generated strings, not secrets, and nothing stops enumeration
or guessing.

## What closes it

This cannot be fixed by validating `session_id` format more strictly — the fix is binding
sessions to an authenticated caller (see [no-authn-authz](no-authn-authz.md)) and checking
ownership before returning a session export. This gap and that one close together, in the same
rollout phase — see [rollout/controlled-rollout-plan.md](../rollout/controlled-rollout-plan.md).
