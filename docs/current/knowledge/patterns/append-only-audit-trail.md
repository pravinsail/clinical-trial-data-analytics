---
type: Pattern
title: Append-Only Audit Trail
description: Every chat turn is logged with tool calls, evidence, and a governance-version fingerprint — but what's actually logged has already drifted from what's documented.
resource: ../../../../dashboard/app/audit.py
tags: [governance, audit, provenance]
timestamp: 2026-06-22T00:00:00Z
---

# Append-Only Audit Trail

`app/audit.py` appends one JSON object per chat turn to `audit_log.jsonl`: timestamp, session ID,
question, tool calls, evidence summary, governance flags, provider/model, stop reason, and a
`kpi_definitions_fingerprint` — an MD5 hash of the KPI thresholds active at startup, so a future
audit can tell exactly which threshold version produced a given answer. This fingerprinting idea
is worth keeping as the dataset and rule set grow: any time governance-bearing reference data
changes, the audit log should be able to say which version was in effect for a given answer.

## What's already inconsistent — keep this honest

`dashboard/ARCHITECTURE.md` states the log "stores provenance metadata only, not the full answer
body." Reading `audit.py` directly: the entry also includes `response_text` — the full answer
text. One of these is now wrong. This isn't a hypothetical drift risk from
[single-source-governance](single-source-governance.md) — it already happened.

This needs a decision, not a docs fix:

- If `response_text` logging is intentional (useful for QA/debugging), the documentation should
  say so, and the privacy/retention question needs to be answered explicitly — see
  [no-authn-authz](../gaps/no-authn-authz.md) and the retention note in the rollout plan.
- If it was accidental scope creep, it should be removed before this log format is relied on by
  more than one operator.

## Why this must hold as data evolves

The log is currently a local flat file with no rotation, retention policy, or access control. As
soon as more than one trusted local operator exists, "append-only audit log" needs to mean
"append-only audit log only the right people can read" — see
[session-export-not-isolated](../gaps/session-export-not-isolated.md).
