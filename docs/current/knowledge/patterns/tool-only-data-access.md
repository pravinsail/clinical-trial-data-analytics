---
type: Pattern
title: Tool-Only Data Access
description: The AI never writes SQL and never reads raw files — it only calls approved Python tools or submits structured JSON to a deterministic compiler.
resource: ../../../../dashboard/app/queries.py
tags: [governance, ai-safety, anti-hallucination]
timestamp: 2026-06-22T00:00:00Z
---

# Tool-Only Data Access

The AI has exactly two ways to reach data:

1. A named tool in [`app/queries.py`](../../../../dashboard/app/queries.py) (e.g. `get_enrollment_gap`),
   which returns a fixed, pre-shaped result.
2. `run_governed_analysis`, which submits a structured JSON request that
   [`app/query_engine.py`](../../../../dashboard/app/query_engine.py) validates against an
   allow-listed metric/dimension/filter catalog, then compiles into parameterized SQL itself.

The AI never assembles a SQL string. This is what makes SQL injection structurally impossible
(not just unlikely) and what makes every executed query traceable to a named template — see
[structured-evidence-and-citation](structured-evidence-and-citation.md).

## Why this must hold as data evolves

Every time a new table or metric is added, the temptation will be to give the AI a faster path —
"just let it query this one new table directly, it's low-risk." That is exactly how this property
erodes: one exception at a time, each individually defensible, until the AI has de facto raw
access and the governance layer is theater.

**Rule:** a new table is not AI-visible until it has a named tool or an entry in the approved
metric catalog. No exceptions, regardless of how harmless a specific table looks.

## Where this is tested

`dashboard/tests/test_query_engine.py` asserts that invalid metrics/dimensions/filters are
rejected with structured error codes rather than executed. Any new metric added to the catalog
needs an equivalent rejection test, not just a success-path test.
