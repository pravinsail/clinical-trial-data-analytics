---
type: Gap
title: Ephemeral In-Memory Store
description: The analytical store is SQLite in-memory, rebuilt from CSV on every process start, single process, no concurrency model beyond check_same_thread=False.
resource: ../../../../dashboard/app/database.py
tags: [modernization, persistence, scalability]
timestamp: 2026-06-22T00:00:00Z
---

# Ephemeral In-Memory Store

`get_connection()` builds a `sqlite3.connect(":memory:", check_same_thread=False)` database from
21 CSVs on first access and holds it as a module-level singleton. There is no persistence between
restarts, no migration story, and no real concurrency control — `check_same_thread=False` lets
multiple threads share the connection, but SQLite's own write-serialization is the only thing
preventing corruption under concurrent writes (and this workspace currently has no writes outside
startup, which is the only reason this hasn't mattered yet).

## Why this doesn't scale past the sandbox

- Every restart re-derives the entire dataset from CSV — fine for a 21-table, ~3,300-row PoC;
  not fine once real data volumes or multiple studies are involved.
- Single process means no horizontal scaling — two app instances would each load their own
  independent in-memory copy with no shared state.
- No point-in-time snapshot story: there is exactly one "current" dataset, no versioning, no way
  to answer "what did the data look like when this audit-logged answer was generated" beyond the
  `kpi_definitions_fingerprint` hash — see [append-only-audit-trail](../patterns/append-only-audit-trail.md).

## What to rebuild it into

A durable analytical store (managed Postgres, or a proper warehouse if study count grows) with:

- a defined migration/schema-version story instead of `df.to_sql(..., if_exists="replace")`
- the same fail-closed startup validation this workspace already has in
  `app/validation.py` — that posture is worth keeping, just pointed at the new store
- a real data-refresh boundary, see [csv-manual-ingestion](csv-manual-ingestion.md)
