# Detailed Architecture — V1

Date: 2026-06-01

## Purpose

This document is the detailed architecture reference for v1 of the Clinical Trial Analytics Dashboard. It extends the higher-level [dashboard/ARCHITECTURE.md](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/dashboard/ARCHITECTURE.md:1) by focusing on:

- the full tech stack
- runtime data flow
- separation of backend, query, governance, and AI responsibilities
- the different classes of AI tool calls
- the exact way governed data is passed to the model
- how references, provenance, and evidence metadata are generated

## Solution Scope

This workspace is a governed analytics PoC for the synthetic single-study dataset `MOCK-TROPION-B01`.

Core design constraints:

- single-study scope
- synthetic data only
- aggregate analytics only
- no arbitrary AI-authored SQL
- explicit governance over fields, dimensions, filters, and output grain

## Tech Stack

### Application layer

- Backend framework: FastAPI
- Runtime server: Uvicorn
- Language: Python 3
- Frontend: vanilla HTML, CSS, and JavaScript

### Data and analytics layer

- Analytical store: in-memory SQLite
- CSV ingestion: `pandas.read_csv()`
- Validation: custom Python validation rules in [dashboard/app/validation.py](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/dashboard/app/validation.py:1)
- Query execution: deterministic Python query helpers plus governed SQL compilation

### Frontend libraries

- Charting: Chart.js
- Markdown rendering: marked
- HTML sanitization: DOMPurify

### AI provider layer

- Anthropic via tool-use protocol
- OpenAI via function calling
- Kimi via OpenAI-compatible function calling

### Persistence and traceability

- Runtime analytics DB: in-memory only
- Chat audit log: append-only JSONL file
- Session export: API endpoint over the audit log

## High-Level Architecture

```mermaid
flowchart TD
    A["CSV-backed synthetic sources"] --> B["Startup validation"]
    B --> C["In-memory SQLite"]
    C --> D["Derived views"]
    C --> E["Named query helpers"]
    D --> E
    C --> F["Governed query engine"]
    D --> F
    E --> G["FastAPI endpoints"]
    F --> G
    G --> H["Dashboard UI"]
    G --> I["Governed AI chat API"]
    I --> J["LLM provider abstraction"]
    J --> K["Anthropic / OpenAI / Kimi"]
    I --> L["Audit log + session export"]
```

## Runtime Components

### 1. Data source layer

The workspace loads 21 CSV-backed tables from `clinical_trial_mock_poc_csv/`.

Core operational tables:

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

Expanded domain tables:

- `site_master_extended`
- `trial_milestones`
- `regulatory_milestones`
- `participant_milestones`
- `protocol_versions`
- `study_portfolio`
- `study_team_assignments`
- `tmf_milestones`

### 2. Validation and database bootstrap

Bootstrap is implemented in [dashboard/app/database.py](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/dashboard/app/database.py:1).

Startup sequence:

1. Read all expected CSV files.
2. Load them into an in-memory SQLite database.
3. Create four derived views.
4. Run workspace validation checks.
5. Refuse startup if validation fails.

Validation checks in [dashboard/app/validation.py](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/dashboard/app/validation.py:1):

- required CSV files exist
- required schema columns exist
- `column_policy.csv` references valid table/column pairs
- approved query-engine metrics reference valid dimensions, filters, and KPI columns

### 3. Derived analytical views

Four SQLite views are created after ingestion:

- `site_startup_metrics`
- `country_monthly_metrics`
- `trial_monthly_metrics`
- `trial_country_monthly_metrics`

These views provide the derived layer used for:

- startup duration
- enrollment rate per site per month
- screening rate
- screen failure rate
- country and study monthly rollups

### 4. Backend API layer

The API surface is implemented in [dashboard/app/main.py](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/dashboard/app/main.py:1).

Major endpoint families:

- dashboard KPI and visualization endpoints
- expanded operational endpoints
- validation and provider metadata endpoints
- AI chat endpoint
- chat session export endpoint

Representative business endpoints:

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
- `POST /api/chat`
- `GET /api/chat/session-export`

### 5. Frontend presentation layer

The frontend is implemented in:

- [dashboard/frontend/index.html](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/dashboard/frontend/index.html:1)
- [dashboard/frontend/app.js](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/dashboard/frontend/app.js:1)

Primary UI sections:

- KPI card grid
- executive summary signal cards
- trend and country charts
- site risk table
- milestone, regulatory, startup, and protocol panels
- governed assistant side panel
- provider/API key settings panel
- coverage scope and known gaps panel

## Governance Model

### Policy source

The machine-readable governance source is `clinical_trial_mock_poc_csv/column_policy.csv`.

Key policy fields:

- `exposure_status`
- `allowed_operations`
- `allowed_grain`
- `row_level_allowed`
- `sensitivity_class`
- `minimum_group_size`
- `valid_values_note`

### Governance rules enforced in the system

- hidden fields are excluded from the visible AI catalog
- subject-level raw rows are never returned
- some subject-level grouped results apply minimum-group-size suppression
- the AI is study-scoped to `MOCK-TROPION-B01`
- out-of-scope requests are explicitly refused

### Prompt-level governance

The governed system prompt lives in [dashboard/app/ai_chat.py](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/dashboard/app/ai_chat.py:1).

Important prompt rules:

- every factual claim must come from a tool result
- the AI must not invent, estimate, or interpolate
- responses must cite tools, source tables/views, filters, and refresh timestamp
- patient identity, AE interpretation, and prediction requests must be refused
- hidden fields must not be mentioned or queried

## AI Architecture

### Flow summary

```mermaid
sequenceDiagram
    participant User
    participant UI as Dashboard UI
    participant API as /api/chat
    participant Chat as ai_chat.py
    participant Provider as Provider abstraction
    participant Tool as Governed tool layer
    participant Engine as Query engine

    User->>UI: Ask analytics question
    UI->>API: POST /api/chat
    API->>Chat: ai_chat(messages, provider, model, api_key)
    Chat->>Provider: system prompt + tool schemas + messages
    Provider->>Tool: call named tool or governed analysis
    Tool-->>Provider: structured result with provenance
    Provider-->>Chat: final text + tool calls
    Chat-->>API: response + tool_calls + analysis_ids
    API->>API: append audit metadata
    API-->>UI: governed answer payload
```

### Provider abstraction

Provider handling is implemented in [dashboard/app/providers.py](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/dashboard/app/providers.py:1).

Design intent:

- all providers receive the same governance harness
- all providers use the same tool registry
- each provider runs its own protocol-specific agent loop
- all providers return the same normalized result shape

Supported providers:

- `anthropic`
- `openai`
- `kimi`

Provider protocols:

- Anthropic: `tool_use`
- OpenAI: `function_calling`
- Kimi: OpenAI-compatible `function_calling`

### Tool schema and tool registry

The model does not call Python functions directly. It sees tool schemas and calls tool names with structured JSON inputs.

Implementation:

- tool schema list: `TOOLS` in [dashboard/app/ai_chat.py](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/dashboard/app/ai_chat.py:166)
- tool registry map: `TOOL_REGISTRY` in [dashboard/app/ai_chat.py](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/dashboard/app/ai_chat.py:574)

Current tool count: 20

## Division Of AI Tool Calls

The AI tool layer is intentionally divided into distinct categories so the model has narrow, deterministic ways to answer different question classes.

### A. Named KPI and data tools

These are for fixed business questions and official KPI answers.

Tools:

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

Primary role:

- answer official KPI questions
- return stable business-friendly payloads
- avoid pushing KPI questions into the generic governed analysis path

### B. Catalog and profile tools

These help the AI discover allowed data safely before analysis.

Tools:

- `get_governed_data_catalog`
- `get_field_profile`

Primary role:

- explain available data coverage
- expose visible semantic field inventory
- profile valid categorical values before analysis
- prevent the model from querying invalid or hidden fields

### C. Expanded domain tools

These cover milestone, regulatory, startup, protocol, and portfolio questions.

Tools:

- `get_milestone_status`
- `get_regulatory_approval_status`
- `get_participant_milestones`
- `get_site_startup_timeline`
- `get_protocol_versions`
- `get_study_portfolio`
- `get_screening_metrics`

Primary role:

- answer operational timeline and context questions
- avoid overloading generic semantic analysis for common domain requests

### D. Governed semantic analysis tool

Tool:

- `run_governed_analysis`

Primary role:

- support controlled ad hoc aggregate analysis
- accept only structured requests
- validate intent against the approved metric catalog
- compile deterministic SQL from safe templates

## Governed Query Engine

The governed semantic query engine is implemented in [dashboard/app/query_engine.py](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/dashboard/app/query_engine.py:1).

### What the model sends

The model sends structured intent, not SQL.

Representative request shape:

```json
{
  "analysis_type": "breakdown",
  "metric": "query_count_by_domain",
  "filters": {
    "study_id": "MOCK-TROPION-B01"
  },
  "reasoning": "Need open query distribution by domain",
  "dimension": "query_domain",
  "limit": 20,
  "order": "desc"
}
```

### What the engine validates

- metric is in the approved metric catalog
- analysis type is supported
- `study_id` filter is present and scoped correctly
- requested dimension is allowlisted for that metric
- requested filters are allowlisted for that metric
- `kpi_column` is allowlisted for site KPI trend analysis
- row limits and comparison constraints are valid

### Approved metric coverage

The engine currently supports 19 approved metrics spanning:

- subject status and screening
- discontinuations and arm balance
- deviation categories and aging
- query domains and query resolution time
- enrollment velocity
- site KPI trends
- milestones and regulatory status
- screening and enrollment rate metrics
- site startup duration
- protocol amendment count

### SQL generation model

The engine does not generate free-form SQL.

Instead it compiles from fixed template families such as:

- `tmpl_breakdown_aggregated`
- `tmpl_trend_enrollment`
- `tmpl_trend_site_kpi`
- `tmpl_milestone_list`

### Evidence package shape

When governed analysis runs successfully, it returns a structured evidence package that includes:

- `analysis_id`
- `analysis_type`
- `metric`
- `metric_business_name`
- `dimension`
- `kpi_column`
- `source_table`
- `filters_applied`
- `sql_template_id`
- `compiled_sql_hash`
- `row_count`
- `minimum_group_size_applied`
- `data`
- `refresh_timestamp`
- `governance_note`

This evidence package is the main bridge between the deterministic analytics layer and the AI answer layer.

## How Data Is Provided To The AI

The AI does not read raw CSV files, SQLite tables, or Python objects directly.

Instead, the AI gets data through the following controlled path:

1. The provider receives the user messages, the system prompt, and the tool schemas.
2. The model decides which tool to call.
3. Python executes the tool against approved query logic.
4. The tool returns a structured dictionary result.
5. That structured result is serialized and sent back into the provider’s tool loop.
6. The model produces the final natural-language answer from the tool result only.

### Data contract style

Tool results are structured business payloads, not arbitrary blobs. Typical fields include:

- `data`
- `kpi`
- `kpi_definition`
- `source_tables` or `source_table`
- `filters_applied`
- `refresh_timestamp`
- `governance_note`
- `analysis_id` for governed analysis

### Why this matters

This approach ensures:

- the model cannot see hidden raw fields unless the backend explicitly returns them
- the model cannot fabricate SQL joins or unsupported drilldowns
- provenance metadata is available at answer time
- deterministic backend controls remain separate from natural-language synthesis

## How References And Provenance Are Produced

The system prompt requires the model to cite:

- which tool(s) it called
- source tables or views used
- filters applied
- the data refresh timestamp

### Backend support for references

The backend enables this by returning provenance metadata in nearly every tool result:

- named helper tools return `source_tables`, `filters_applied`, and `refresh_timestamp`
- field-profile tools return `source_table`, distribution metadata, and governance context
- governed analysis returns `analysis_id`, `source_table`, `filters_applied`, `sql_template_id`, `compiled_sql_hash`, and `governance_note`

### Reference model in practice

There are two layers of reference:

1. Human-facing references in the answer text.
2. Machine-facing provenance in tool results and audit metadata.

This split is important:

- the user sees readable citations
- the system keeps a stronger evidence trail than what is shown in the UI

## Chat Response And Audit Shapes

### Chat API response

The normalized AI result returned by `ai_chat()` includes:

- `response`
- `tool_calls`
- `analysis_ids`
- `provider`
- `model`
- `protocol`
- `stop_reason`

Implementation reference:

- [dashboard/app/ai_chat.py](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/dashboard/app/ai_chat.py:635)

### Tool call audit trail

Internal provider loops collect tool calls in the form:

- `tool`
- `input`
- internal `_result`

Before returning to the browser:

- `_result` is removed
- `analysis_id` values are extracted and surfaced separately

### Audit log behavior

Audit logging is implemented in [dashboard/app/audit.py](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/dashboard/app/audit.py:1).

Each completed turn writes one JSONL record containing:

- UTC timestamp
- session ID
- question preview
- tools called and input-key summary
- tool count
- analysis IDs
- provider
- model
- stop reason

The audit log intentionally stores provenance metadata rather than full answer text.

## End-To-End Data Flow

```mermaid
flowchart LR
    A["clinical_trial_mock_poc_csv/*.csv"] --> B["database.py load step"]
    B --> C["SQLite :memory:"]
    C --> D["Derived views"]
    C --> E["queries.py named tools"]
    D --> E
    C --> F["query_engine.py validated analysis"]
    D --> F
    E --> G["main.py business endpoints"]
    F --> G
    G --> H["frontend/app.js dashboard fetches"]
    G --> I["/api/chat"]
    I --> J["ai_chat.py"]
    J --> K["providers.py protocol loop"]
    K --> L["Tool schema call"]
    L --> E
    L --> F
    K --> M["Final governed answer"]
    M --> N["audit.py JSONL metadata log"]
```

## Practical Division Of Responsibilities

### `database.py`

- ingestion
- SQLite bootstrapping
- view creation
- validation trigger
- shared query connection

### `validation.py`

- schema checks
- policy-reference checks
- metric-contract checks

### `queries.py`

- named business tools
- domain-specific helper tools
- field catalog and profile helpers
- wrapper entrypoint into governed analysis

### `query_engine.py`

- metric catalog
- validation logic
- deterministic SQL compilation
- evidence package creation

### `providers.py`

- provider-specific tool loop implementation
- provider normalization
- protocol abstraction

### `ai_chat.py`

- governed system prompt
- tool schema definitions
- tool registry wiring
- final chat payload normalization

### `main.py`

- API contract layer
- timeout handling
- provider metadata endpoint
- chat endpoint
- audit invocation
- frontend file serving

## Architectural Strengths In V1

- strong separation between analytics execution and answer synthesis
- explicit governance layer rather than implicit prompt-only control
- provider portability without changing business tool logic
- provenance-ready result contracts
- startup validation prevents silent drift in data or policy

## Known Architectural Limits In V1

- single-study scope only
- SQLite rebuilt at startup
- no persistent analytical warehouse
- live provider interaction depends on external API keys
- audit log stores metadata only, not full answer bodies
- no user-facing downloadable evidence package yet
- browser E2E exists but is not fully active in this environment

## Recommended Companion Docs

- [dashboard/ARCHITECTURE.md](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/dashboard/ARCHITECTURE.md:1)
- [dashboard/governed_analysis_spec.md](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/dashboard/governed_analysis_spec.md:1)
- [docs/current/runbook.md](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/docs/current/runbook.md:1)
- [docs/current/v1-release-notes.md](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/docs/current/v1-release-notes.md:1)
- [docs/current/demo-showcase-guide.md](/Users/pravinsail/selfhosted/solution%20ideas/Clinical%20Trial%20data%20Analytics/docs/current/demo-showcase-guide.md:1)
