---
type: Index
title: Gaps to Rebuild
description: Implementation choices that are correct for a one-operator localhost demo but will not survive multiple real users or real pharma data.
tags: [okf, modernization, gaps]
timestamp: 2026-06-22T00:00:00Z
---

# Gaps to Rebuild

None of these are bugs — they're scope decisions appropriate to a single-operator localhost PoC.
They become liabilities the moment a second untrusted user, a second study, or real (even
de-identified) data enters the picture. Each links to the [rollout phase](../rollout/controlled-rollout-plan.md)
that should close it — don't fix these piecemeal inside the sandbox phase, since several of them
only make sense to fix once an identity layer exists.

- [Ephemeral in-memory store](ephemeral-in-memory-store.md) — no persistence, single process, rebuilt from CSV on every start.
- [No authentication or authorization](no-authn-authz.md) — every endpoint is open to anyone who can reach the port.
- [Session export not isolated](session-export-not-isolated.md) — already exploitable today, not just a future risk.
- [Client-supplied API keys](client-supplied-api-keys.md) — provider keys can be sent from the browser per request.
- [Single-study hardcoded scope](single-study-hardcoded-scope.md) — `MOCK-TROPION-B01` is a literal constant in the validator.
- [CSV manual ingestion](csv-manual-ingestion.md) — no connection to a real EDC/CTMS source or refresh pipeline.
