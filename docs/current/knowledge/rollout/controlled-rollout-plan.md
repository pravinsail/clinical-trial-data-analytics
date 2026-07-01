---
type: Rollout Plan
title: Controlled Rollout Plan — Sandbox to Multi-User Pharma Deployment
description: Phased plan for scaling this PoC to multiple users and studies in a pharma org while keeping the governance patterns intact.
resource: ../../../../dashboard/ARCHITECTURE.md
tags: [rollout, pharma, governance, multi-user]
timestamp: 2026-06-22T00:00:00Z
---

# Controlled Rollout Plan

Each phase is a trust boundary, not a feature list. Don't pull a later-phase feature (e.g.
real EDC data) into an earlier phase (e.g. no auth) — that's how the gaps in
[`gaps/`](../gaps/index.md) turn from "scoped PoC limitation" into "incident."

## Phase 0 — Sandbox (current state)

**Who:** one trusted operator, localhost only.
**Data:** synthetic only (`MOCK-TROPION-B01`).

This phase exists to prove the governance shape works at all: tool-only access, single-source
field exposure, structured evidence, citation, suppression. Every pattern in
[`patterns/`](../patterns/index.md) should already hold here — that's the exit bar, not a stretch
goal.

**Exit criteria:** `python3 -m pytest dashboard/tests -q` green (currently 78 passed, 1 skipped),
demo script clean end-to-end.

**Known-open, accepted at this phase:** every item in [`gaps/`](../gaps/index.md). All of them
are acceptable *because* there is exactly one trusted operator and no real data. None of them are
acceptable past Phase 0.

## Phase 1 — Controlled pilot

**Who:** a small named group (e.g. one study team), still inside an internal network.
**Data:** still synthetic or fully de-identified — not yet real PHI/PII-adjacent data.

Closes, minimally:

- [no-authn-authz](../gaps/no-authn-authz.md) — at least SSO-gated access, even without full RBAC
  yet (one trust tier is fine if the group really is uniform).
- [session-export-not-isolated](../gaps/session-export-not-isolated.md) — sessions bound to the
  now-authenticated caller.
- [client-supplied-api-keys](../gaps/client-supplied-api-keys.md) — server-managed keys per
  environment, settings-panel key entry removed.
- The [append-only-audit-trail](../patterns/append-only-audit-trail.md) drift: explicitly decide
  whether `response_text` retention is intentional, and if so, move the log off a local flat file
  before more than one person's questions are in it.

Still open at this phase: [ephemeral-in-memory-store](../gaps/ephemeral-in-memory-store.md),
[single-study-hardcoded-scope](../gaps/single-study-hardcoded-scope.md),
[csv-manual-ingestion](../gaps/csv-manual-ingestion.md) — the pilot group is small and known
enough that these remain acceptable scoped risk, not yet incidents.

## Phase 2 — Controlled multi-study, multi-role

**Who:** multiple study teams, multiple roles (CRA, CTM, sponsor, vendor) — the point at which
"one undifferentiated viewer" stops being true.
**Data:** real or de-identified, multiple studies.

Closes:

- [single-study-hardcoded-scope](../gaps/single-study-hardcoded-scope.md) — caller-scoped study
  allow-list replaces the hardcoded constant; the validator's *requirement* of a study filter is
  unchanged, only the source of the allowed value.
- [no-authn-authz](../gaps/no-authn-authz.md) fully — `column_policy.csv` gains a `role`/`audience`
  dimension so exposure varies by caller, not just by field. This extends
  [single-source-governance](../patterns/single-source-governance.md) rather than replacing it —
  the rule "no field is referenced anywhere until it's declared in the policy file" still holds,
  the policy file just gets richer.
- [ephemeral-in-memory-store](../gaps/ephemeral-in-memory-store.md) and
  [csv-manual-ingestion](../gaps/csv-manual-ingestion.md) together — a durable store with a real
  ingestion pipeline, keeping the existing fail-closed validation posture pointed at the new
  source.

## Phase 3 — Production controlled environment

**Who:** the full intended org audience.
**Data:** real data, real retention obligations.

Adds process, not new patterns:

- A formal change-control process over `governance_policy.md` and `column_policy.csv` — the
  single-source-of-truth property from Phase 0 doesn't change, but "edited directly" becomes
  "edited through review," because the blast radius of a governance change is now the whole org,
  not one operator.
- A real data-retention/PHI policy for whatever the audit trail ended up storing in Phase 1.
- A security review of the now-real auth, RBAC, and multi-study boundaries before go-live —
  specifically re-testing the exact gap class that [session-export-not-isolated](../gaps/session-export-not-isolated.md)
  represented in Phase 0: every endpoint that takes a caller-scoped identifier needs a test that
  proves a different caller can't read it.

## What never changes across phases

Every pattern in [`patterns/`](../patterns/index.md) holds at every phase. Phases add identity,
durability, and process around the data layer — none of them are a reason to let the AI write
SQL, let a field skip the policy file, drop the citation requirement, lower disclosure-control
rigor, or stop logging. If a phase's implementation work seems to require relaxing one of those,
that's a signal the implementation approach is wrong, not that the pattern doesn't apply yet.
