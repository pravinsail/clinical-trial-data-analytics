# Clinical Trial Analytics Dashboard

A governed, FastAPI-based clinical-trial KPI dashboard with a multi-provider AI assistant (Anthropic / OpenAI / Kimi) that can only answer through pre-approved tools and validated queries — never free-form SQL.

## Why this exists

Clinical trial operations teams need fast answers to questions like *"which sites have the highest screen-failure rate?"* or *"how many open queries are aging past 30 days?"* — but in a regulated environment, "just let the LLM query the database" is not an acceptable answer. Hallucinated numbers, invented joins, or an AI that reveals a hidden/sensitive field are real risks.

This project is a proof-of-concept for **governed AI-assisted analytics**: the assistant never writes or sees raw SQL, never touches subject-level rows directly, and every factual claim it makes must come from a structured tool result with provenance (source table, filters applied, refresh timestamp). A machine-readable policy file (`column_policy.csv`) — not just prompt instructions — decides which fields, grains, and operations are allowed. The goal is to show what "trustworthy AI on top of operational data" looks like when governance is treated as a first-class design constraint, not an afterthought.

## Key Features

- **Governed KPI dashboard** — 8 KPI cards, an executive summary, and expanded views for enrollment, queries, screen failures, deviations, milestones, regulatory status, site startup, protocol history, and portfolio context, all served from FastAPI endpoints.
- **In-memory SQLite analytics layer** — 21 CSV-backed source tables loaded via `pandas` into `sqlite3`, plus 4 derived SQLite views (site startup metrics, country/trial/monthly rollups) rebuilt fresh on every startup.
- **Startup validation gate** — the app refuses to start if required CSVs/columns are missing, if `column_policy.csv` references invalid table/column pairs, or if the approved KPI metric catalog references invalid dimensions/filters. This is real, working validation code, not a doc claim (`dashboard/app/validation.py`).
- **Governed AI assistant with multi-provider switching** — a single `AI_PROVIDER` environment variable (`anthropic` | `openai` | `kimi`) selects the LLM backend at runtime. All three providers share the same system prompt, the same 20-tool registry, and the same governed query engine; each just runs its own protocol-specific tool-calling loop (Anthropic `tool_use`, OpenAI `function_calling`, Kimi via an OpenAI-compatible endpoint). See `dashboard/app/providers.py`.
- **Governed semantic query engine, not free-form SQL** — the AI sends structured intent (`analysis_type`, `metric`, `dimension`, `filters`), which is validated against an approved catalog of 19 metrics and compiled into SQL from fixed templates (`dashboard/app/query_engine.py`). The model never generates SQL itself.
- **Field-level governance** — `clinical_trial_mock_poc_csv/column_policy.csv` defines exposure status, allowed operations/grain, row-level access, sensitivity class, and minimum-group-size suppression per field; hidden fields are excluded from the AI's visible data catalog.
- **Append-only audit logging** — every chat turn writes a JSONL record (timestamp, session ID, question preview, tools called, provider/model, stop reason) plus a session-export API endpoint.
- **Automated test suite** — pytest coverage for the query engine, API endpoints, query helpers, validation logic, and chat orchestration (78 passed, 1 skipped as of the last verified run; the skip is browser E2E, which requires a local Playwright install).

## Screenshots

**Dashboard — KPI overview**
![Dashboard overview](docs/screenshots/01-dashboard-overview.png)

**Dashboard — expanded operational views** (worsening countries, risk watch, monthly enrollment pace, site risk status, screen failure rate by country)
![Dashboard operational views](docs/screenshots/02-dashboard-operational-views.png)

**Governed AI assistant — answering with cited evidence**
![AI chat answering an enrollment question, with data provenance shown](docs/screenshots/03-ai-chat-enrollment-gap.png)
![AI chat explaining a KPI status, with data provenance shown](docs/screenshots/04-ai-chat-kpi-explanation.png)

Every AI answer above cites its source tool, source table, filters applied, and refresh timestamp via the "Data provenance" panel — this is the governance model described below, not just prompt wording.

### Honest gaps (not yet done)

- Browser E2E tests are scaffolded (`dashboard/tests/test_browser_e2e.py`) but skipped by default — Playwright isn't installed in this environment.
- No persistent database — SQLite is entirely in-memory and rebuilt from CSV on every restart.
- No user-facing downloadable evidence export (audit log stores metadata, not full answer text).
- Single-study scope only (`MOCK-TROPION-B01`); this is a PoC, not a multi-tenant product.
- Live AI provider calls require a real API key from that provider — nothing works "for free" out of the box.

## Architecture

```mermaid
flowchart TD
    A["clinical_trial_mock_poc_csv/*.csv\n(21 synthetic source tables)"] --> B["Startup validation\napp/validation.py"]
    B --> C["In-memory SQLite\napp/database.py"]
    C --> D["4 derived views\n(startup, country, trial, country-monthly)"]
    C --> E["Named query helpers\napp/queries.py"]
    D --> E
    C --> F["Governed query engine\napp/query_engine.py\n(19 approved metrics)"]
    D --> F
    E --> G["FastAPI endpoints\napp/main.py"]
    F --> G
    G --> H["Dashboard UI\nvanilla JS + Chart.js\nfrontend/index.html, app.js"]
    G --> I["POST /api/chat"]
    I --> J["Governed system prompt\n+ tool schemas\napp/ai_chat.py"]
    J --> K["Provider router\napp/providers.py\n(AI_PROVIDER env var)"]
    K --> L["Anthropic (tool_use)"]
    K --> M["OpenAI (function_calling)"]
    K --> N["Kimi / Moonshot\n(OpenAI-compatible)"]
    L --> O["Tool call executes against\nE and F (never raw SQL from the model)"]
    M --> O
    N --> O
    O --> J
    J --> P["Cited answer + tool_calls\n+ analysis_ids"]
    P --> H
    P --> Q["Append-only audit log\napp/audit.py (JSONL)"]
```

The column-policy CSV (`clinical_trial_mock_poc_csv/column_policy.csv`) is the governance source of truth consumed by both the query engine and the AI's data catalog tool — it is what actually enforces which fields/grains are visible, not just prompt wording.

## AI Chat Architecture & Data Privacy

The diagram above shows where the chat feature sits in the system. This one zooms into a narrower question: **exactly what data crosses the network to the external LLM provider (Anthropic / OpenAI / Kimi), and what never leaves your own machine.**

```mermaid
flowchart TD
    U["User question\n(dashboard chat UI)"] --> TOOLREG

    subgraph LOCAL["Stays on your infrastructure — never sent to the LLM"]
        RAWDB[("Full SQLite database\nall 21 tables, all columns")]
        POLICY["column_policy.csv\nexposure_status = hidden/visible\nsensitivity_class, minimum_group_size"]
        ENGINE["Governed query engine\nfixed SQL templates only\napp/query_engine.py, app/queries.py"]
        SUPPRESS["Group-size suppression\ngroups smaller than 5 rows dropped"]
        TOOLREG["Tool registry — 21 named tools\napp/ai_chat.py"]
        AUDIT[("Audit log (JSONL, local file)\nquestion preview + tools called\n+ provider/model — not full answer text")]
    end

    RAWDB --> ENGINE
    POLICY -->|excludes hidden fields\nbefore query runs| ENGINE
    ENGINE --> SUPPRESS
    SUPPRESS --> TOOLREG
    TOOLREG --> AUDIT
    TOOLREG ==>|"aggregate, policy-filtered\ntool RESULT only"| PAYLOAD

    subgraph CROSSING["Crosses the trust boundary over the network"]
        PAYLOAD["System prompt (governance rules text, no data)\n+ tool name/schema list (no data)\n+ conversation so far\n+ aggregate tool result (JSON)"]
    end

    PAYLOAD ==>|API call| LLM

    subgraph EXTERNAL["External LLM provider (Anthropic / OpenAI / Kimi)"]
        LLM["Model reasons over the payload,\npicks the next tool or drafts the final answer\nprovider chosen by AI_PROVIDER env var"]
    end

    LLM ==>|"tool_use request,\nor cited final answer text"| PAYLOAD
    PAYLOAD -->|"if tool_use: executed\nlocally against real data"| TOOLREG
    PAYLOAD -->|final answer + citations| U
```

**Crosses the boundary to the LLM provider:**
- The system prompt (`governance_policy.md`) — governance rules as text, contains no trial data
- Tool names and JSON schemas — parameter shapes only, no data
- The conversation so far (user questions, prior assistant answers)
- Tool *results* — but only after they've already been through the governed query engine, so they're aggregate rollups with hidden fields and small-group cells (n < 5) already stripped out

**Never leaves your infrastructure:**
- The raw SQLite database and source CSVs — the LLM never gets a connection string, credentials, or direct query access
- Raw SQL — the model can't write SQL; it sends structured intent (`metric`, `dimension`, `filters`) that the query engine compiles from fixed templates
- Individual subject/visit/site rows — every tool result is aggregate-only by construction
- Fields marked `exposure_status=hidden` in `column_policy.csv` (e.g. identifiers) — excluded from the AI's data catalog before a query is ever built
- The audit log — written locally to `dashboard/audit_log.jsonl`, never transmitted anywhere

This means the choice of LLM provider is a comparatively low-stakes decision from a data-exposure standpoint: swapping `AI_PROVIDER` from `anthropic` to `openai` or `kimi` changes who processes already-governed, already-aggregated results — it does not change what's exposed, because the exposure decision is made locally, before the network call happens.

## Tech Stack

**Backend**
- Python 3, [FastAPI](https://fastapi.tiangolo.com/), [Uvicorn](https://www.uvicorn.org/)
- `sqlite3` (in-memory) + `pandas` for CSV ingestion
- `anthropic` and `openai` Python SDKs (Kimi/Moonshot reuses the OpenAI SDK against a different `base_url`)

**Frontend**
- Vanilla HTML/CSS/JavaScript (no framework, no `package.json`/build step)
- [Chart.js](https://www.chartjs.org/) for charts, [marked](https://marked.js.org/) for markdown rendering, [DOMPurify](https://github.com/cure53/DOMPurify) for HTML sanitization (loaded via CDN in `index.html`)

**Testing**
- `pytest` for the primary suite; `Playwright` (optional) for scaffolded browser E2E tests

**Data**
- Synthetic CSVs generated by `clinical_trial_mock_poc_csv/generate_expanded_data.py`

Exact pinned dependencies live in `dashboard/requirements.txt`.

## Setup / Running Locally

```bash
# from the project root
cd dashboard
pip install -r requirements.txt

# provide at least one provider API key as an environment variable
export ANTHROPIC_API_KEY=your-key-here     # or OPENAI_API_KEY / KIMI_API_KEY
# optionally choose the provider explicitly (defaults to "anthropic")
export AI_PROVIDER=anthropic               # anthropic | openai | kimi
# optionally override the model
export AI_MODEL=claude-sonnet-4-6

python3 run.py
```

Then open `http://127.0.0.1:8000`. The dashboard KPIs and views work with no API key at all — only the AI chat panel needs a provider key (it can also be entered directly in the browser's settings panel for a local-only demo instead of setting an env var).

Run the test suite:

```bash
python3 -m pytest dashboard/tests -q
```

Never commit real API keys. Only `.env.example`-style placeholders belong in version control; a real `.env` is already excluded via `.gitignore`.

## Project Status

**Working proof-of-concept using entirely synthetic data.** The backend, governance/validation layer, dashboard, and all three AI provider integrations are implemented and covered by an automated test suite (78 passed / 1 skipped in the last verified run). This is a single-study PoC, not a production or multi-tenant system — see "Honest gaps" above for what's intentionally out of scope for v1.

## Synthetic Data Notice

**All data in this repository is synthetic/mock. No real patient, site, or trial data is included.** The dataset (`clinical_trial_mock_poc_csv/`) is explicitly documented as generated mock data:

> "Synthetic operational mock data for AI grounding PoC; no real patient/site rows." — `clinical_trial_mock_poc_csv/metadata.json`

Subject records use synthetic identifiers (e.g. `subject_id_fake`), and the study (`MOCK-TROPION-B01`) is a fictional workspace loosely modeled after a public clinical trial registry entry for illustrative realism — no real participant data is used anywhere in this project.

## License

MIT — see [LICENSE](LICENSE).
