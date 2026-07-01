---
type: Pattern
title: Structured Evidence and Citation
description: Every governed-analysis response returns a traceable evidence package, and the system prompt requires citing it in every answer.
resource: ../../../../dashboard/governed_analysis_spec.md
tags: [anti-hallucination, provenance, evidence]
timestamp: 2026-06-22T00:00:00Z
---

# Structured Evidence and Citation

`run_governed_analysis` never returns bare numbers. Every response includes `analysis_id`,
`source_table`, `filters_applied`, `sql_template_id`, `compiled_sql_hash`, `refresh_timestamp`,
and a `governance_note` (see `governed_analysis_spec.md` §3). `governance_policy.md` rule 3 then
requires the AI to cite tool, source table, filters, and refresh timestamp in every response.

This is the actual anti-hallucination mechanism for the demo — not a disclaimer, a structural
requirement that every claim resolve to a specific deterministic query that can be re-run and
checked.

## Why this must hold as data evolves

Each new SQL template family (today there are four — `tmpl_breakdown_aggregated`,
`tmpl_trend_enrollment`, `tmpl_trend_site_kpi`, `tmpl_milestone_list`) must keep returning this
same evidence shape. The failure mode to watch for: a new metric or analysis type implemented as
a "quick" helper that returns a result without `source_table`/`filters_applied`/`sql_template_id`.
That result is technically correct and structurally uncitable — the prompt's citation rule has
nothing to point to, and grounding silently degrades back into "trust the model."

**Rule:** no new analysis path ships without producing the same evidence package shape as the
existing ones, even if it returns a single number.
