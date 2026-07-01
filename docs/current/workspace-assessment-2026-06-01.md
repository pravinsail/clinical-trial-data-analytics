# Workspace Assessment

Date: 2026-06-01

## Scope Reviewed

This assessment was prepared from the current implementation in:

- `dashboard/app/main.py`
- `dashboard/app/queries.py`
- `dashboard/app/query_engine.py`
- `dashboard/app/ai_chat.py`
- `dashboard/app/database.py`
- `dashboard/app/audit.py`
- `dashboard/app/providers.py`
- `dashboard/frontend/app.js`
- `dashboard/frontend/index.html`
- `dashboard/tests/test_query_engine.py`
- `dashboard/tests/test_api.py`
- `dashboard/tests/test_ai_chat.py`
- `dashboard/tests/test_queries_helpers.py`

## Executive Summary

The workspace is materially ahead of the older root-level documentation that has now been archived. The current solution is a governed clinical trial analytics dashboard with:

- a FastAPI backend
- a vanilla JS dashboard frontend
- an in-memory SQLite analytical layer loaded from CSVs
- a governed AI tool layer
- a semantic query engine that validates structured analysis requests
- multi-provider chat support for Anthropic, OpenAI, and Kimi
- append-only chat audit logging with session export

The current implementation is coherent and aligned with the intended governed analytics design. The main documentation issue was not missing content but drift: several older markdown files still described an earlier 12 to 13 table / 10 tool state.

## Verified Current Functions And Features

### Data layer

- `dashboard/app/database.py` loads 21 CSV-backed tables from `clinical_trial_mock_poc_csv/`.
- The database is SQLite in-memory and is rebuilt on startup.
- Startup validation now checks CSV presence, required schema columns, `column_policy` references, and approved metric contracts.
- Four derived SQLite views are created:
  - `site_startup_metrics`
  - `country_monthly_metrics`
  - `trial_monthly_metrics`
  - `trial_country_monthly_metrics`

### API and dashboard

- `dashboard/app/main.py` exposes:
  - `/api/kpis/summary`
  - `/api/executive-summary`
  - `/api/enrollment/trend`
  - `/api/sites`
  - `/api/queries/aging`
  - `/api/screen-failures`
  - `/api/deviations`
  - `/api/milestones`
  - `/api/regulatory`
  - `/api/startup`
  - `/api/protocol`
  - `/api/portfolio`
  - `/api/validation`
  - `/api/provider`
  - `/api/chat`
  - `/api/chat/session-export`
- The dashboard frontend renders:
  - 8 KPI cards
  - executive summary signal cards
  - worsening-country and risk-watch tables
  - enrollment trend chart
  - query aging chart
  - site risk table
  - screen failure chart
  - milestone status and delay view
  - regulatory delay view
  - startup duration view
  - protocol and portfolio context view
  - governed AI chat panel
  - local provider/API-key settings
  - session-scoped chat ID handling

### Governed tool layer

- `dashboard/app/queries.py` currently exposes:
  - 8 KPI/data tools
  - metadata and KPI definition lookup
  - site risk summary
  - milestone, regulatory, participant, startup, protocol, portfolio, and screening tools
  - governed catalog and field profile tools
  - `run_governed_analysis()`
- This is substantially broader than the older documentation that described only 10 governed tools.

### Governed semantic query engine

- `dashboard/app/query_engine.py` validates analysis requests before execution.
- It supports 19 approved metrics.
- It supports multiple analysis types:
  - `breakdown`
  - `ranking`
  - `trend`
  - `count`
  - `distribution`
  - `comparison`
- It enforces:
  - mandatory `study_id`
  - per-metric allowed dimensions
  - per-metric allowed filters
  - `site_kpi_trend` KPI-column allowlisting
  - comparison-value limits
  - row limits
  - minimum group suppression where applicable
- Returned evidence packages include:
  - `analysis_id`
  - SQL template identifier
  - compiled SQL hash
  - filters applied
  - governance note
  - refresh timestamp

### AI and governance

- `dashboard/app/ai_chat.py` contains a strong governed system prompt with:
  - mandatory tool use
  - refusal rules
  - routing rules for named tools versus governed analysis
  - exposure-status restrictions
  - a static prompt-level catalog summary
- `dashboard/app/providers.py` supports:
  - Anthropic tool use
  - OpenAI function calling
  - Kimi via OpenAI-compatible API

### Audit and traceability

- `dashboard/app/audit.py` appends JSONL audit entries per chat turn.
- `/api/chat/session-export` returns session-specific turn metadata.

### Frontend quality

- Markdown rendering is implemented using `marked` and `DOMPurify`.
- Provider and model selection are surfaced in the UI.
- The chat UI persists provider settings in `localStorage`.
- The dashboard/chat split is resizable and persisted.

## Is The Current Workspace As Expected?

Mostly yes.

The implemented solution matches the expected governed PoC direction:

- the AI does not generate arbitrary SQL
- the governed query engine is real, not just proposed
- the data model is expanded beyond the initial KPI-only scope
- auditability and multi-provider support are implemented
- the frontend already includes the previously missing markdown-rendering improvement

## Confirmed Documentation Drift

These are the main remaining drift points:

- The archived root markdown files describe earlier architecture stages and should not be treated as current-state documentation.

## Verification Status

Static verification completed from code inspection.

Dynamic verification completed:

- `python3 -m pytest dashboard/tests -q` passed with **78 passed, 1 skipped**.
- The earlier failing command was an interpreter mismatch from invoking `pytest` directly rather than `python3 -m pytest`.

## Risks And Gaps

### Operational

- The workspace is now initialized as a local git repository for the v1 release phase.
- The SQLite store is rebuilt at startup, so there is no persistent state outside the CSVs and audit log.

### Documentation

- Current implementation documentation is split between `dashboard/` and legacy notes; this was the main maintainability problem.
- Archived working notes remain useful for history, but should not be treated as active architecture or run-state references.

### Validation

- The governed query engine, API endpoint, helper-tool, and chat-orchestration test suites are passing.
- Browser-level E2E coverage is implemented, but currently skipped in this environment because Playwright is not installed.

## Remaining Feature And Function Extensions

### Highest-value next extensions

1. Add a dedicated dashboard trend explorer for `site_monthly_metrics`.
   The governed trend engine exists, but the dashboard still lacks a first-class visual explorer for worsening/improving site KPIs over time.

2. Add dashboard modules for subject pipeline and query/deviation domain analysis.
   Those are answerable through governed analysis, but still not surfaced as dedicated UI components.

3. Add a user-facing evidence export.
   Audit metadata exists, but there is still no downloadable answer package that includes the response text plus evidence details.

### AI and analytics extensions

1. Add richer governed comparison helpers.
   Examples:
   - country-to-country variance summaries
   - top worsening sites over trailing months
   - milestone slippage concentration by region

2. Add a first-class trend summary tool on top of `site_monthly_metrics`.
   The current engine can return trends, but a dedicated summary tool could classify improving/stable/worsening and simplify AI answers.

3. Add evidence-package export from chat responses.
   The audit log captures provenance metadata, but a user-facing export of question, answer, tool results, and analysis IDs would strengthen review traceability.

### Governance and reliability extensions

1. Install and pin Playwright in the local test environment so browser E2E tests execute instead of skipping.

2. Add live-provider CI or a secure smoke-test workflow for `run_ai_test_cases.py`.
   Provider behavior still depends on manual API-key-backed execution.

3. Add environment bootstrap instructions or a local virtualenv setup note so tests can be run consistently.

### Productization extensions

1. Add a formal `docs/current/runbook.md` for:
   - install
   - env vars
   - run commands
   - test commands
   - data refresh workflow

2. Add persistent configuration management instead of browser-only API-key storage if this is intended for team use.

3. Add authentication and role-based access controls before any move beyond synthetic PoC use.

## Recommended Documentation Baseline Going Forward

Treat these as the active documentation set:

- `docs/current/workspace-assessment-2026-06-01.md`
- `dashboard/ARCHITECTURE.md`
- `dashboard/governed_analysis_spec.md`

Everything else in `docs/archive/` should be considered historical unless it is explicitly refreshed and promoted back into the active set.
