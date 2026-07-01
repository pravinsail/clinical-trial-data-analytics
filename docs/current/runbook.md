# Runbook

## Scope

This runbook covers v1 of the Clinical Trial Analytics Dashboard workspace.

## Runtime

Application entrypoint:

```bash
cd dashboard
python3 run.py
```

Default URL:

- `http://127.0.0.1:8000`

## Environment

Optional provider configuration:

- `AI_PROVIDER=anthropic|openai|kimi`
- `AI_MODEL=<model name>`
- `ANTHROPIC_API_KEY=<key>`
- `OPENAI_API_KEY=<key>`
- `KIMI_API_KEY=<key>`

The dashboard can also accept a provider key in the browser settings panel for local-only demos.

## Data Model

The application loads data from `clinical_trial_mock_poc_csv/`.

V1 runtime model:

- 21 CSV-backed tables
- 4 derived SQLite views
- startup validation before the app is considered healthy

Startup validation checks:

- required CSV files exist
- required columns exist
- `column_policy.csv` references valid tables/views and columns
- approved metrics reference valid dimensions, filters, and KPI columns

## Test Commands

Main suite:

```bash
python3 -m pytest dashboard/tests -q
```

API-only subset:

```bash
python3 -m pytest dashboard/tests/test_api.py -q
```

Browser E2E scaffold:

```bash
python3 -m pytest dashboard/tests/test_browser_e2e.py -q
```

Note:

- Browser E2E coverage is skipped unless Playwright is installed.

## Functional Coverage

Covered by automated tests:

- query engine validation and evidence packaging
- helper tools and governed catalog/profile behavior
- dashboard and expanded API endpoints
- audit export
- chat timeout/error paths
- chat analysis ID extraction
- startup validation

Manual/live-provider validation:

- `dashboard/tests/run_ai_test_cases.py`

This requires:

- a running local server
- a valid external provider API key
- network access to the provider

## Key Endpoints

Dashboard/API:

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

Chat and audit:

- `POST /api/chat`
- `GET /api/chat/session-export`

## Release State

This v1 phase is considered complete for:

- governed KPI analytics
- governed semantic analysis
- expanded operational dashboard visibility
- startup validation
- automated local validation

## Remaining Beyond V1

- install Playwright locally and activate browser E2E execution
- secure live-provider smoke validation workflow
- evidence export including answer body
- trend explorer for `site_monthly_metrics`
- subject pipeline and domain-specific dashboard modules
