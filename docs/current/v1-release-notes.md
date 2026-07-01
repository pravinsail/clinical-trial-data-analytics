# V1 Release Notes

Date: 2026-06-01

## Release Summary

This phase is finalized as **v1** of the Clinical Trial Analytics Dashboard solution.

## Delivered In V1

- Governed FastAPI analytics backend
- In-memory SQLite analytical model built from 21 CSV-backed source tables
- 4 derived views for startup and monthly rollups
- 8 KPI dashboard cards
- Governed semantic query engine with 19 approved metrics
- Expanded APIs and dashboard views for:
  - executive summary
  - milestones
  - regulatory status
  - startup timelines
  - protocol history
  - portfolio context
- Governed AI chat with Anthropic, OpenAI, and Kimi provider support
- Append-only audit logging and chat session export
- Startup validation for:
  - CSV presence
  - schema expectations
  - `column_policy` references
  - approved metric consistency
- Automated validation across query engine, API, helpers, validation, and chat flow
- Browser E2E test scaffold

## Validation Status

Verified command:

```bash
python3 -m pytest dashboard/tests -q
```

Verified result at v1 close:

- `78 passed, 1 skipped`

Skip reason:

- Playwright-based browser E2E tests are present but skipped until Playwright is installed locally.

## Not Included In V1

- fully executing browser E2E in this environment
- automated live-provider integration in CI
- user-facing evidence export package
- dedicated dashboard trend explorer for `site_monthly_metrics`
- dedicated dashboard modules for subject pipeline and domain-specific breakdowns

## V1 Outcome

V1 is suitable as a governed synthetic-data PoC release with:

- working dashboard
- governed AI interface
- validated backend contracts
- documented operational run path
