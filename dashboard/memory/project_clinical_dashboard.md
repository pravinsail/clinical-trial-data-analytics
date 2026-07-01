---
name: clinical-trial-dashboard
description: Clinical trial analytics dashboard project — architecture, stack, location, and run instructions
metadata:
  type: project
---

## Project: Clinical Trial Analytics Dashboard

**Location:** `~/selfhosted/solution ideas/Clinical Trial data Analytics/dashboard/`

**Goal:** Governed analytics assistant — dashboard metrics + AI chat that answers ONLY from pre-defined SQL queries. Not "ChatGPT over data." Built on Claude tool_use agentic pattern.

**Stack:**
- Python 3.9 / FastAPI + uvicorn
- SQLite in-memory (21 CSV-backed tables loaded at startup from `../clinical_trial_mock_poc_csv/`)
- Anthropic, OpenAI, and Kimi provider support through a shared abstraction
- Vanilla JS + Chart.js (no build step) frontend served via FastAPI StaticFiles

**Run:**
```
export ANTHROPIC_API_KEY=sk-ant-...
cd dashboard/
python3 run.py
# → http://localhost:8000
```

**Architecture — governance harness:**
- `app/queries.py`: named KPI tools + catalog/profile tools + expanded domain tools + governed analysis entry
- `app/ai_chat.py`: governed system prompt + tool registry + provider-agnostic tool-use loop
- `app/main.py`: FastAPI + `/api/chat` endpoint
- `app/query_engine.py`: structured request validator + deterministic SQL compiler + evidence package
- Agentic loop: User → provider → approved tool call(s) → governed SQL/data access → cited response

**KPIs covered (from kpi_definitions.csv):**
1. Enrollment Gap (enrollment_plan table, country × month)
2. Open Query Count (queries table, status != Closed)
3. Median Query Age (queries, Python median computation)
4. Screen Failure Rate (subjects, screen_failed_flag = 1)
5. Activation Delay (sites table)
6. Late Visit Rate (visits, window_deviation_flag = 1 OR missed_visit_flag = 1)
7. Protocol Deviation Count (deviations table)
8. Data Freshness (studies + source_reference)

**Current expanded coverage beyond KPI cards:**
- governed field catalog and field profiling via `column_policy`
- milestone and regulatory tracking
- participant milestone dates
- site startup timelines
- protocol version history
- study portfolio context
- governed aggregate/trend/comparison analysis with 19 approved metrics

**Key fix:** Pandas reads CSV booleans as Python True/False → stored as SQLite integers 0/1, not strings 'True'/'False'. Comparisons use `= 1` not `= 'True'`.

**Why:** PoC for governed AI analytics in clinical trials. Demonstrates that AI can answer grounded questions without hallucinating, with source citations and RAG status.

**Verified test command:**
```bash
python3 -m pytest dashboard/tests -q
```
