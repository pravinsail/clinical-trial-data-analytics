---
type: Pattern
title: Statistical Disclosure Control
description: Groups smaller than a threshold are suppressed ("<5"), and row-level subject data is never returned, regardless of who is asking.
resource: ../../../../dashboard/app/query_engine.py
tags: [governance, privacy, disclosure-control]
timestamp: 2026-06-22T00:00:00Z
---

# Statistical Disclosure Control

Subject-level metrics in the approved catalog carry a `minimum_group_size` (currently 5). Groups
below that threshold are replaced with the string `"<5"` rather than the real count. Separately,
`row_level_allowed = False` on subject fields means no tool or template ever returns individual
subject rows, no matter what is asked.

`governed_analysis_spec.md` §6 is explicit that this is deliberate even on synthetic data: "This
is statistical disclosure control — a standard in clinical data to prevent re-identification even
in mock datasets."

## Why this must hold as data evolves

The *mechanism* (a per-metric suppression threshold enforced by the compiler, not by the AI's
judgment) is correct and should not change. The *threshold value* (5) is a PoC placeholder and
must not silently carry over to real data:

- Real trial sites can be far smaller than this synthetic dataset's 35-site, 342-subject scale —
  a threshold tuned for this PoC may be too permissive (or too strict) for a site with 6 enrolled
  subjects.
- The right threshold is a per-domain decision (set by the study protocol/biostatistics function),
  not an engineering default.

**Rule:** when this moves to real or even de-identified data, `minimum_group_size` needs an
explicit review pass per metric before go-live — it's a clinical/regulatory decision wearing an
engineering parameter's clothes.
