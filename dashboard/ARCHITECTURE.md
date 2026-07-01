# Clinical Trial Analytics Dashboard — Current Workspace Architecture

> **Study:** `MOCK-TROPION-B01`  
> **Scope:** synthetic single-study governed analytics PoC  
> **Status:** expanded data model, governed query engine, AI tool routing, audit logging, and frontend rendering are implemented in this workspace  
> **Verification:** `python3 -m pytest dashboard/tests -q` passed on 2026-06-01 with **78 passed, 1 skipped**

## Overview

This workspace serves a governed clinical analytics dashboard and AI assistant over a synthetic trial dataset. The solution is intentionally single-study scoped. The AI never writes SQL and never reads raw files directly. It can only answer by calling approved Python tools that either:

- return one named KPI
- return governed catalog metadata
- return a field profile for an allowed column
- run a validated structured analysis request through the governed query engine

The stack is:

- **Frontend:** vanilla HTML/CSS/JS in `dashboard/frontend/`
- **API:** FastAPI app in `dashboard/app/main.py`
- **Data store:** in-memory SQLite built from CSV files at startup
- **Governance:** `column_policy.csv` + AI routing/system prompt + validator
- **AI providers:** Anthropic, OpenAI, and Kimi through a shared abstraction
- **Audit:** append-only JSONL turn log with session export endpoint

## Current Solution Shape

### Data model

The current mock dataset includes **21 CSV-backed tables** in `clinical_trial_mock_poc_csv/`:

- `studies`
- `sites`
- `subjects`
- `visits`
- `queries`
- `enrollment_plan`
- `deviations`
- `kpi_definitions`
- `site_monthly_metrics`
- `source_reference`
- `ai_tool_test_cases`
- `data_dictionary`
- `column_policy`
- `site_master_extended`
- `trial_milestones`
- `regulatory_milestones`
- `participant_milestones`
- `protocol_versions`
- `study_portfolio`
- `study_team_assignments`
- `tmf_milestones`

The current row counts are:

| Table | Rows |
|---|---:|
| `studies` | 1 |
| `sites` | 35 |
| `subjects` | 342 |
| `visits` | 1736 |
| `queries` | 420 |
| `enrollment_plan` | 96 |
| `deviations` | 115 |
| `kpi_definitions` | 15 |
| `site_monthly_metrics` | 280 |
| `source_reference` | 4 |
| `ai_tool_test_cases` | 31 |
| `data_dictionary` | 137 |
| `column_policy` | 208 |
| `site_master_extended` | 35 |
| `trial_milestones` | 15 |
| `regulatory_milestones` | 60 |
| `participant_milestones` | 6 |
| `protocol_versions` | 3 |
| `study_portfolio` | 1 |
| `study_team_assignments` | 15 |
| `tmf_milestones` | 1 |

### Derived views

`dashboard/app/database.py` builds **4 SQLite views** after CSV load:

- `site_startup_metrics`
- `country_monthly_metrics`
- `trial_monthly_metrics`
- `trial_country_monthly_metrics`

These views provide the low-friction derived layer for screening rates, enrollment rate per site per month, startup duration, and country/trial monthly rollups.

### Governance model

`clinical_trial_mock_poc_csv/column_policy.csv` is the machine-readable governance source. It classifies fields using:

- `exposure_status`
- `allowed_operations`
- `allowed_grain`
- `row_level_allowed`
- `sensitivity_class`
- `minimum_group_size`
- `valid_values_note`

Key governance properties:

- hidden fields are excluded from the AI-visible catalog
- subject-level rows are never returned
- minimum group size suppression is applied where configured
- the system remains scoped to `MOCK-TROPION-B01`

## Runtime Architecture

```mermaid
flowchart TD
    User["User"]

    subgraph FE["Frontend"]
        UI["Dashboard + Chat UI"]
    end

    subgraph API["FastAPI"]
        Main["app/main.py"]
        Audit["app/audit.py"]
    end

    subgraph GOV["Governed AI Layer"]
        Prompt["app/ai_chat.py\nSystem prompt + tool schemas + routing"]
        Providers["app/providers.py\nAnthropic / OpenAI / Kimi"]
    end

    subgraph QRY["Governed Query Layer"]
        Queries["app/queries.py\nNamed KPI tools + catalog/profile tools + expanded domain tools"]
        Engine["app/query_engine.py\nvalidate -> compile -> execute -> evidence package"]
    end

    subgraph DATA["SQLite In-Memory DB"]
        Loader["app/database.py\nCSV loader + derived views"]
    end

    User --> UI
    UI --> Main
    Main --> Prompt
    Prompt --> Providers
    Prompt --> Queries
    Prompt --> Engine
    Engine --> Loader
    Queries --> Loader
    Main --> Audit
```

## Data Boundary & Governance Flow

> Complements the Runtime Architecture diagram above by showing exactly what crosses the
> network boundary to the cloud LLM provider on every chat turn, and which governance
> checkpoint applies at each step.

```mermaid
flowchart TD
    User["User"]

    subgraph LOCAL["Local — this workspace (network boundary)"]
        FE["Frontend\ndashboard + chat UI"]
        MAIN["app/main.py — FastAPI"]
        CHAT["app/ai_chat.py\nsystem prompt + 20 tool schemas + routing"]
        QUERIES["app/queries.py\napproved tool functions"]
        ENGINE["app/query_engine.py\nvalidate -> compile parameterized SQL -> execute"]
        POLICY["column_policy.csv\nhidden fields, row_level_allowed,\nminimum_group_size, sensitivity_class"]
        DB["SQLite in-memory\nbuilt from 21 CSVs at startup"]
        VALIDATE["_validate_response()\nflags hidden-field leaks + no-tool-no-refusal"]
        AUDIT["app/audit.py\nmetadata-only log — no answer body, no raw data"]
    end

    subgraph CLOUD["Cloud — LLM provider (Anthropic / OpenAI / Kimi)"]
        LLM["Model\nrouter + summarizer only —\nnever sees CSVs, SQLite, or raw rows"]
    end

    User --> FE --> MAIN --> CHAT
    CHAT == "system prompt + tool schemas + question" ==> LLM
    LLM == "tool call: structured JSON intent only\ne.g. metric + dimension + filters" ==> CHAT
    CHAT --> QUERIES --> ENGINE
    ENGINE <--> POLICY
    ENGINE <--> DB
    ENGINE -. "raw rows / CSV contents\nNEVER cross the boundary" .-> CLOUD
    ENGINE --> QUERIES --> CHAT
    CHAT == "tool RESULT only:\naggregated, group-suppressed, study-scoped" ==> LLM
    LLM == "final cited answer text" ==> CHAT
    CHAT --> VALIDATE --> MAIN --> AUDIT
    MAIN --> FE --> User

    classDef cloud fill:#fde2e2,stroke:#c00,stroke-width:2px;
    class LLM cloud;
    classDef policy fill:#e2f0fd,stroke:#06c,stroke-width:1px;
    class POLICY policy;
```

**Crosses the boundary on every turn:** system prompt, tool schemas, the user's question, and
tool *results* (already aggregated, suppressed, and study-scoped).

**Never crosses the boundary:** CSV file contents, the SQLite connection, raw subject/visit
rows, and any field marked `hidden` in `column_policy.csv`.

**Governance checkpoints applied before anything reaches the cloud model:**

| Checkpoint | Enforced by | Effect |
|---|---|---|
| Hidden field exclusion | `column_policy.csv` → `exposure_status=hidden` | `subject_id_fake`, `visit_id`, `query_id`, etc. never appear in the catalog the model can see |
| Row-level block | `column_policy.csv` → `row_level_allowed=False` | Only aggregated/grouped rows are ever returned |
| Minimum group size | `query_engine.py` suppression (`<5`) | Small-cell counts are masked before leaving the box |
| Study scope | hardcoded `filters.study_id == MOCK-TROPION-B01` | Prevents cross-study leakage by construction |
| Topic refusal | `governance_policy.md` rules | Patient identity, AE outcomes, predictions refused before any tool runs |
| Post-response check | `ai_chat.py:_validate_response` | Flags hidden-field mentions or unexplained no-tool-call answers after the fact |
| Audit without payload | `app/audit.py` | Logs tool names/metadata only — not the answer body or raw data |

## Backend Components

### `app/database.py`

Responsibilities:

- loads all 21 CSV-backed tables into SQLite
- keeps a module-level singleton connection
- creates the 4 derived views
- exposes `query_db(sql, params)`

Important design choices:

- SQLite is in-memory and rebuilt at process start
- `pandas.read_csv()` is used for ingestion
- the derived layer is SQL-based, not materialized as extra CSVs

### `app/queries.py`

This is the approved tool layer. The AI cannot access data through any other module.

The current implementation includes:

- **10 named KPI/data tools**
  - `get_enrollment_gap`
  - `get_open_query_count`
  - `get_median_query_age`
  - `get_screen_failure_rate`
  - `get_activation_delay`
  - `get_late_visit_rate`
  - `get_deviation_count`
  - `get_dataset_metadata`
  - `get_kpi_definition`
  - `get_site_risk_summary`
- **catalog/profile tools**
  - `get_governed_data_catalog`
  - `get_field_profile`
- **expanded domain tools**
  - `get_milestone_status`
  - `get_regulatory_approval_status`
  - `get_participant_milestones`
  - `get_site_startup_timeline`
  - `get_protocol_versions`
  - `get_study_portfolio`
  - `get_screening_metrics`
- **governed analysis entry**
  - `run_governed_analysis`

These functions cover:

- official dashboard KPIs
- catalog/coverage discovery
- categorical field profiling
- milestone and regulatory timelines
- startup and portfolio context
- governed ad hoc aggregate analysis

### `app/query_engine.py`

The governed query engine validates structured JSON requests and compiles approved SQL templates. It currently exposes **19 approved metrics**.

Current template families:

- `tmpl_breakdown_aggregated`
- `tmpl_trend_enrollment`
- `tmpl_trend_site_kpi`
- `tmpl_milestone_list`

Core behavior:

- validates `analysis_type`
- validates metric membership in the approved catalog
- requires `filters.study_id == MOCK-TROPION-B01`
- validates dimension and filter allowlists
- validates `kpi_column` for site KPI trends
- parameterizes values with `?`
- returns structured evidence packages
- returns structured errors instead of raising validation exceptions

The current engine handles the expanded milestone/startup/protocol domain without introducing unrestricted SQL generation.

### `app/ai_chat.py`

This module contains:

- the governed system prompt
- the tool schema registry
- routing rules
- the provider-agnostic chat entrypoint

The current tool registry exposes **20 tools**:

- 10 named KPI/data tools
- 2 catalog/profile tools
- 7 expanded domain tools
- 1 governed analysis tool

Routing is explicit:

- named KPIs route to named tools
- coverage questions route to `get_governed_data_catalog`
- categorical discovery routes to `get_field_profile`
- governed aggregate questions route to `run_governed_analysis`
- patient identity, AE outcome, and prediction questions are refused

### `app/providers.py`

Provider abstraction currently supports:

- `anthropic`
- `openai`
- `kimi`

The providers all normalize to the same behavior:

- receive system prompt + messages + tool schemas
- execute the tool-use loop
- return final text, tool call audit data, and stop reason

### `app/main.py`

Main API capabilities:

- dashboard read endpoints:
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
- governed AI endpoint:
  - `POST /api/chat`
- audit export endpoint:
  - `GET /api/chat/session-export`

Current hardening already in place:

- lifespan startup instead of deprecated startup hook
- localhost-only CORS
- per-message length limits
- request-level message count limit
- API timeout via `asyncio.wait_for`
- non-fatal audit logging

## Testing

The current automated test suite lives in `dashboard/tests/` and validates the governed query engine, FastAPI endpoints, audit export path, governed helper tools, and chat orchestration behavior against the loaded mock dataset.

Verified current command:

```bash
python3 -m pytest dashboard/tests -q
```

Current verified result:

- **78 passed, 1 skipped**

Important note:

- invoking `pytest` directly may resolve to a different interpreter on this machine
- use `python3 -m pytest ...` to ensure the same interpreter is used as the installed dependencies

### `app/audit.py`

Audit logging is implemented and writes one JSON object per completed chat turn.

Captured fields:

- timestamp
- session ID
- question preview
- tools called
- tool count
- analysis IDs
- provider
- model
- stop reason

The log intentionally stores provenance metadata only, not the full answer body.

## Frontend

### `frontend/index.html`

The SPA shell includes:

- dashboard panel
- chat panel
- provider settings panel
- coverage panel
- CDN dependencies for Chart.js, `marked`, and DOMPurify

### `frontend/app.js`

Current frontend behavior includes:

- KPI grid rendering
- chart rendering
- site table rendering
- governed chat UI
- provider/model/API-key settings persistence
- session ID generation in `sessionStorage`
- markdown rendering with DOMPurify sanitization
- tool call chips and provider chips in chat messages
- resizable dashboard/chat split

## Testing

### Unit tests

Current automated test coverage is split across:

- `dashboard/tests/test_query_engine.py`
- `dashboard/tests/test_api.py`
- `dashboard/tests/test_ai_chat.py`
- `dashboard/tests/test_queries_helpers.py`

The current suite contains **78 passing pytest tests** plus **1 skipped browser E2E module** covering:

- evidence package structure
- validator error cases
- original metric set
- expanded metric set
- milestone template support
- group suppression behavior
- filter and dimension constraints
- dashboard data endpoints
- chat API validation, timeout, and audit logging behavior
- session export behavior
- governed helper tools and catalog/profile functions
- chat analysis ID extraction and provider error handling
- startup CSV/schema/metric validation
- browser E2E scaffolding that runs when Playwright is installed

Verified in this workspace:

```bash
python3 -m pytest dashboard/tests -q
# 78 passed, 1 skipped
```

### Integration runner

`dashboard/tests/run_ai_test_cases.py` runs the governed AI against the live API using the current CSV catalog in `clinical_trial_mock_poc_csv/ai_tool_test_cases.csv`.

Current catalog size:

- **31 test cases** (`Q001`–`Q031`)

Execution requirements:

- running FastAPI server
- provider selection
- valid API key

This runner verifies:

- expected tool routing
- refusal behavior
- end-to-end governed answer generation

## What Changed From the Earlier Minimal Solution

Compared with the original smaller mock workspace, the current solution has added:

- 8 expanded source tables
- 4 derived views
- expanded governance rows in `column_policy.csv`
- milestone/startup/protocol/portfolio/team domain coverage
- executive summary and expanded dashboard API endpoints
- catalog/profile tools
- governed analysis spec document
- governed query engine support for 19 metrics
- audit logging and session export
- startup validation for CSV presence, schema expectations, and metric contracts
- provider selection and frontend rendering hardening

## Remaining Constraints

The current workspace is still intentionally limited in these ways:

- single-study boundary only
- no cross-study portfolio analytics
- no baseline-version comparison model
- no screening-plan target table
- no treatment-exposure / last-dose table
- no investigator-name exposure through the governed layer
- no dedicated milestone dashboard panel yet; milestone data is exposed through tools, not separate dashboard widgets

Those constraints are not accidental. They preserve the existing governance boundary and keep the validator and prompt routing tractable.

## File Map

```text
dashboard/
├── app/
│   ├── ai_chat.py
│   ├── audit.py
│   ├── database.py
│   ├── main.py
│   ├── providers.py
│   ├── queries.py
│   └── query_engine.py
├── frontend/
│   ├── app.js
│   └── index.html
├── tests/
│   ├── conftest.py
│   ├── run_ai_test_cases.py
│   └── test_query_engine.py
├── ARCHITECTURE.md
├── audit_log.jsonl
├── governed_analysis_spec.md
├── requirements.txt
└── run.py

clinical_trial_mock_poc_csv/
├── ai_tool_test_cases.csv
├── column_policy.csv
├── data_dictionary.csv
├── deviations.csv
├── enrollment_plan.csv
├── kpi_definitions.csv
├── participant_milestones.csv
├── protocol_versions.csv
├── queries.csv
├── regulatory_milestones.csv
├── site_master_extended.csv
├── site_monthly_metrics.csv
├── sites.csv
├── source_reference.csv
├── studies.csv
├── study_portfolio.csv
├── study_team_assignments.csv
├── subjects.csv
├── tmf_milestones.csv
├── trial_milestones.csv
└── visits.csv
```
