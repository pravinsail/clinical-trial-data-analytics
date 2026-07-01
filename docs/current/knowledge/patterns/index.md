---
type: Index
title: Patterns to Preserve
description: Properties of the current governance design that must hold as data and users scale.
tags: [okf, governance, patterns]
timestamp: 2026-06-22T00:00:00Z
---

# Patterns to Preserve

These are not implementation details — they are the load-bearing design decisions. Each one
exists because of a specific failure mode it prevents. As the dataset grows past one synthetic
study, or as more users get access, these are the things that must be generalized, never dropped.

- [Tool-only data access](tool-only-data-access.md) — the AI never writes SQL or touches raw data.
- [Single-source governance](single-source-governance.md) — exposure rules live in exactly one place.
- [Structured evidence and citation](structured-evidence-and-citation.md) — every answer is traceable to a deterministic query.
- [Statistical disclosure control](statistical-disclosure-control.md) — small-group suppression on subject-level metrics.
- [Append-only audit trail](append-only-audit-trail.md) — every chat turn is logged, including what's already drifted.
