---
type: Gap
title: Single-Study Hardcoded Scope
description: MOCK-TROPION-B01 is a literal required constant in every governed-analysis filter — there is no concept of multiple studies yet.
resource: ../../../../dashboard/governed_analysis_spec.md
tags: [modernization, multi-tenancy, scope]
timestamp: 2026-06-22T00:00:00Z
---

# Single-Study Hardcoded Scope

The validator requires `filters.study_id == "MOCK-TROPION-B01"` on every request — not as a
default, as a hardcoded constant. `governed_analysis_spec.md` §6 explains why deliberately:

> `MOCK-TROPION-B01` is the only study in this PoC database. Requiring it as a mandatory filter
> establishes the pattern for production, where the study_id would be scoped to the authenticated
> user's studies. It also prevents cross-study data leakage by design.

This is worth reading carefully: the constraint itself (every query must be scoped to a study,
enforced by the validator, not left to the AI's discretion) is a [pattern to preserve](../patterns/tool-only-data-access.md).
Only the *hardcoded single value* is the gap.

## Why this doesn't scale past one study

`dashboard/ARCHITECTURE.md` already lists "no cross-study portfolio analytics" as an intentional
current constraint. The moment a second study is added, every place that assumes one study
implicitly (the hardcoded constant, the single-instance frontend, the single governance policy
file) needs to become "the caller's authorized study or studies," not removed entirely.

## What to rebuild it into

- Replace the hardcoded constant with a caller-scoped allow-list of study IDs, populated from
  whatever identity/authorization layer closes [no-authn-authz](no-authn-authz.md).
- Keep the validator's behavior of *rejecting* any request without a study filter — only the
  source of the allowed value(s) changes, from a constant to a lookup.
