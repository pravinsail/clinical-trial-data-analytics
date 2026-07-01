---
type: Pattern
title: Single-Source Governance
description: Field exposure, sensitivity, and suppression rules live only in column_policy.csv and governance_policy.md — never duplicated into application code.
resource: ../../../../clinical_trial_mock_poc_csv/column_policy.csv
tags: [governance, single-source-of-truth]
timestamp: 2026-06-22T00:00:00Z
---

# Single-Source Governance

`column_policy.csv` classifies every field with `exposure_status`, `allowed_operations`,
`row_level_allowed`, `sensitivity_class`, and `minimum_group_size`. The system prompt in
[`dashboard/governance_policy.md`](../../../../dashboard/governance_policy.md) states this
explicitly:

> Changes to governance rules must be made here — NOT in application code.

This is a real constraint, not a comment. It means there is exactly one file a reviewer needs to
read to know what the AI is and isn't allowed to expose — not a system prompt *and* a validator
*and* a tool registry that all need to agree.

## Why this must hold as data evolves

The risk isn't a single bad decision — it's drift. Every new column added without a
`column_policy.csv` row is a column with undefined exposure, which today's loader and validator
will not catch (it's a CSV row, not a schema constraint). The discipline that has to scale with
the dataset: **no new column is referenced by any tool, prompt, or template until it has a
`column_policy.csv` row.**

## A live example of what drift looks like

`dashboard/ARCHITECTURE.md` currently states the audit log "stores provenance metadata only, not
the full answer body." `dashboard/app/audit.py` now logs `response_text` (the full answer) on
every turn. That's the same failure mode this pattern exists to prevent, just in documentation
instead of governance code — see [append-only-audit-trail](append-only-audit-trail.md). The fix
in both cases is the same: one declared source of truth, checked before anything is added that
duplicates or contradicts it.
