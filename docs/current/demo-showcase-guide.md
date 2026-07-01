# Demo Showcase Guide

Date: 2026-06-01

## Purpose

This document is the team-facing demo guide for the Clinical Trial Analytics Dashboard PoC. It is intended to help reviewers quickly understand:

- what the solution does
- which features are implemented today
- where the governance guardrails are enforced
- how data flows from source files to dashboard and AI answers
- which screenshots to review during a read-through or live demo

## Solution Summary

The solution is a governed clinical trial analytics PoC for the synthetic study `MOCK-TROPION-B01`. It combines:

- a FastAPI backend
- an in-memory SQLite analytical layer built from 21 CSV-backed source tables
- a governed dashboard with KPI, trend, milestone, startup, protocol, and portfolio views
- a governed AI assistant that can answer only through approved tools and validated analysis requests
- validation and auditability controls for safe demo use

This is intentionally not a free-form BI chatbot. The AI is constrained to approved analytics functions and refuses out-of-scope questions.

## Recommended Reading Order

1. Review the dashboard overview screenshot.
2. Read the feature walkthrough below.
3. Review the guardrails section.
4. Review the data-flow diagram.
5. Use the screenshot checklist when preparing a live walkthrough.

## Screenshot 1: Dashboard Overview

Use this as the primary overview image in the demo pack.

![Dashboard overview](../../Screenshot%202026-06-01%20at%2014.19.41.png)

What this screenshot already shows:

- study banner and synthetic PoC labeling
- 8 KPI cards
- executive monitoring sections such as worsening countries and risk watch
- trend and country charts
- site risk table
- milestone, regulatory, startup, and protocol/portfolio panels
- governed analytics assistant on the right

## Feature Walkthrough

### 1. Executive trial visibility

The dashboard provides an at-a-glance operational readout through:

- 8 KPI cards for enrollment, query, screening, visit, deviation, and freshness status
- executive summary signals for latest-month risk
- worsening-country and high-risk-site monitoring
- charts for enrollment trend, open queries, and screen failure rate

### 2. Expanded operational views

Beyond the KPI cards, the dashboard includes dedicated views for:

- milestone status and delays
- country regulatory delay summary
- site startup duration by country and longest startup sites
- protocol version history
- portfolio and participant milestone context
- workspace validation status

### 3. Governed AI assistant

The assistant is not positioned as a general chatbot. It is a governed analytics surface that:

- answers only from approved database queries
- routes official KPI questions to named KPI tools
- routes aggregate analysis to a validated governed analysis engine
- surfaces provider and model selection for local demo use
- keeps session-scoped chat history and supports session export

### 4. Validation and auditability

The solution includes operational controls that are useful in a team demo:

- startup validation for CSV presence, schema, policy references, and metric contracts
- visible validation health in the UI
- append-only audit logging for chat turns
- session export endpoint for traceability

## Guardrails To Highlight In The Demo

These are the most important safety and governance points to call out explicitly.

### Data guardrails

- The dataset is synthetic PoC data only.
- The workspace is scoped to a single study: `MOCK-TROPION-B01`.
- Hidden fields are excluded from the AI-visible catalog.
- Subject-level raw rows are not returned to the user.
- Minimum-group-size suppression is enforced where configured.

### AI guardrails

- The AI does not write arbitrary SQL.
- Every factual answer must come from a tool result.
- The system prompt requires source citation, filters applied, and refresh timestamp in answers.
- Coverage and refusal rules are defined centrally in [dashboard/app/ai_chat.py](/Users/pravinsail/selfhosted/solution ideas/Clinical Trial data Analytics/dashboard/app/ai_chat.py:1).

### Refusal examples to demonstrate

- patient names or identities
- adverse event outcome or safety interpretation
- future enrollment predictions
- medical or efficacy interpretation

The UI already includes a visible example prompt for this: `Show patient names.`

## High-Level Data Flow

```mermaid
flowchart LR
    A["Synthetic CSV Sources<br/>21 tables"] --> B["Startup Validation<br/>schema + policy + metric checks"]
    B --> C["In-Memory SQLite<br/>tables + 4 derived views"]
    C --> D["FastAPI Endpoints"]
    C --> E["Governed Query Layer"]
    E --> F["Validated Analysis Engine"]
    D --> G["Dashboard UI"]
    E --> H["Named KPI / Catalog / Domain Tools"]
    F --> I["Governed AI Assistant"]
    H --> I
    I --> J["Audited Team-Facing Answer"]
```

## Suggested Screenshot Set For A Complete Demo Pack

The current workspace already has one strong overview screenshot. To make the documentation complete for team review, add the following four screenshots during the next capture pass.

### Screenshot 2: Coverage Scope And Known Gaps

Capture with the right-side assistant panel open and the `Coverage scope & known gaps` section expanded.

Why it matters:

- shows what is answerable today
- shows where data exists but no dedicated UI exists yet
- shows explicit governed refusal categories

Relevant UI source:

- [dashboard/frontend/index.html](/Users/pravinsail/selfhosted/solution ideas/Clinical Trial data Analytics/dashboard/frontend/index.html:587)

### Screenshot 3: Provider Settings Panel

Capture with the settings panel expanded from the assistant header.

Why it matters:

- shows supported providers
- shows local API key entry for demo use
- shows the note that the key is stored in browser `localStorage` and sent only to the local server

Relevant UI source:

- [dashboard/frontend/index.html](/Users/pravinsail/selfhosted/solution ideas/Clinical Trial data Analytics/dashboard/frontend/index.html:555)

### Screenshot 4: Guardrail Refusal Example

Capture a refusal flow using the prompt `Show patient names.` once an API key is configured.

Why it matters:

- proves that the AI is governed rather than open-ended
- reinforces that hidden or identity-level data is not exposed

Relevant governance source:

- [dashboard/app/ai_chat.py](/Users/pravinsail/selfhosted/solution ideas/Clinical Trial data Analytics/dashboard/app/ai_chat.py:18)

### Screenshot 5: Governed Answer With Evidence

Capture one successful governed answer to a question such as:

- `Which query domains have most open queries?`
- `How many subjects discontinued and why?`
- `Germany enrollment gap trend over 6 months`

Why it matters:

- shows business usefulness beyond static dashboard cards
- demonstrates governed tool-backed reasoning over approved data

## Suggested Live Demo Flow

Use this as a 5 to 7 minute walkthrough.

1. Start on the dashboard overview and explain that the scope is a single-study governed analytics PoC.
2. Walk through the KPI cards and executive summary areas.
3. Move down to milestones, regulatory, startup, and protocol/portfolio panels to show broader operational coverage.
4. Open the assistant coverage panel and explain answerable scope, known gaps, and refusals.
5. Open settings and show local provider/API key configuration.
6. Run one approved analytics question.
7. Run one refusal question such as `Show patient names.` to demonstrate guardrails.

## Current Verified State

Verified on 2026-06-01:

- API/helper/validation tests passed: `20 passed`
- Browser E2E test module exists but is skipped in this environment because Playwright is not installed
- One full dashboard screenshot is already present in the repository root

## Known Demo Constraints

- This is a synthetic-data PoC, not a production system.
- The SQLite analytical store is rebuilt on startup.
- Live AI responses require a valid provider API key.
- The current environment does not expose the browser automation runtime needed to capture additional automated screenshots from within Codex.

## Supporting References

- [README.md](/Users/pravinsail/selfhosted/solution ideas/Clinical Trial data Analytics/README.md:1)
- [dashboard/ARCHITECTURE.md](/Users/pravinsail/selfhosted/solution ideas/Clinical Trial data Analytics/dashboard/ARCHITECTURE.md:1)
- [docs/current/runbook.md](/Users/pravinsail/selfhosted/solution ideas/Clinical Trial data Analytics/docs/current/runbook.md:1)
- [docs/current/workspace-assessment-2026-06-01.md](/Users/pravinsail/selfhosted/solution ideas/Clinical Trial data Analytics/docs/current/workspace-assessment-2026-06-01.md:1)
