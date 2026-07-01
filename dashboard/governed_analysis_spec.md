# Governed Semantic Analysis — JSON Contract Specification

> **Phase 3 design document** for `run_governed_analysis`.  
> This document defines the full JSON request schema, approved metric catalog,
> evidence package format, and 15 canonical example request/response pairs.  
> The backend in `query_engine.py` was built to this contract.

---

## 1. JSON Request Schema

Every request to `run_governed_analysis` must be a JSON object.

### Required fields (all requests)

| Field | Type | Allowed values | Notes |
|---|---|---|---|
| `analysis_type` | string | `breakdown`, `ranking`, `trend`, `count`, `distribution`, `comparison` | Determines query shape |
| `metric` | string | See §2 Approved Metrics | Must be in the approved catalog |
| `filters` | object | — | Must contain `study_id`; see allowed filter columns per metric |
| `filters.study_id` | string | `"MOCK-TROPION-B01"` | Always required; hardcoded constant |
| `reasoning` | string | Free text, max 500 chars | AI must explain why this metric/dimension was chosen |

### Optional fields

| Field | Type | Required for | Notes |
|---|---|---|---|
| `dimension` | string | `breakdown`, `ranking`, `comparison` | Must be in the metric's `allowed_dimensions` |
| `kpi_column` | string | `site_kpi_trend` metric only | One of the 7 allowed KPI column names |
| `compare_values` | array of strings | `comparison` analysis | 2–10 dimension values to compare |
| `limit` | integer | — | Max rows returned. Default 20, cap 200 |
| `order` | string | `ranking` | `"asc"` or `"desc"`. Default `"desc"` |
| `filters.country` | string | — | Country name filter (where allowed) |
| `filters.site_id` | string | — | Site ID filter (where allowed) |
| `filters.arm` | string | — | Treatment arm filter |
| `filters.severity` | string | — | Deviation severity filter |
| `filters.query_status` | string | — | Query status filter |
| `filters.query_priority` | string | — | Query priority filter |
| `filters.deviation_status` | string | — | Deviation status filter |
| `filters.subject_status` | string | — | Subject status filter |

### Analysis type requirements

| `analysis_type` | Required additional fields | Behaviour |
|---|---|---|
| `breakdown` | `dimension` | GROUP BY one categorical column |
| `ranking` | `dimension`, `order` | Same as breakdown, explicit sort direction |
| `trend` | varies | For `enrollment_velocity`: no extra fields. For `site_kpi_trend`: `kpi_column` required |
| `count` | none | No GROUP BY; returns a single aggregate value |
| `distribution` | `dimension` | Alias for breakdown; same backend |
| `comparison` | `dimension`, `compare_values` | Breakdown filtered to the listed dimension values |

### Validation rules enforced by the backend

1. `analysis_type` must be in the allowed enum — `INVALID_ANALYSIS_TYPE`
2. `metric` must exist in `APPROVED_METRICS` — `INVALID_METRIC`
3. `filters.study_id` must equal `MOCK-TROPION-B01` — `MISSING_STUDY_FILTER`
4. `dimension` (if present) must be in the metric's `allowed_dimensions` — `INVALID_DIMENSION`
5. Every key in `filters` (beyond `study_id`) must be in the metric's `allowed_filters` — `INVALID_FILTER_COLUMN`
6. `comparison` requires `compare_values` with 2–10 items — `MISSING_COMPARE_VALUES` / `TOO_MANY_COMPARE_VALUES`
7. `site_kpi_trend` requires `kpi_column` from the 7-item allowlist — `MISSING_KPI_COLUMN` / `INVALID_KPI_COLUMN`

---

## 2. Approved Metric Catalog

The AI is only permitted to use these 19 metric IDs.

| `metric_id` | Business name | Source table | Calculation | Allowed dimensions | Allowed filters | Group suppression |
|---|---|---|---|---|---|---|
| `screen_failure_count` | Screen Failure Count | `subjects` | `SUM(screen_failed_flag = 1)` | screen_failure_reason, country, site_id, arm, age_band, sex | country, site_id, arm, subject_status | Yes (min 5) |
| `screen_failure_rate` | Screen Failure Rate (%) | `subjects` | `100 × failures / total_screened` | country, site_id, arm | country, site_id | No |
| `subject_count_by_status` | Subject Count by Status | `subjects` | `COUNT(*)` | subject_status, country, site_id, arm, age_band, sex | country, site_id, arm, subject_status | Yes (min 5) |
| `discontinuation_count` | Discontinuation Count | `subjects` | `SUM(discontinuation_flag = 1)` | discontinuation_reason, country, site_id, arm | country, site_id, arm | Yes (min 5) |
| `arm_enrollment_balance` | Arm Enrollment Balance | `subjects` | `COUNT(*) WHERE enrolled_date IS NOT NULL` | arm, country, site_id | country, site_id | Yes (min 5) |
| `deviation_count_by_category` | Protocol Deviation Count by Category | `deviations` | `COUNT(*)` | deviation_category, severity, deviation_status, country, site_id | country, site_id, severity, deviation_status | No |
| `deviation_aging_open` | Open Deviation Aging | `deviations` | `COUNT(*) WHERE status != Closed` | deviation_category, severity, country, site_id | country, site_id, severity | No |
| `query_count_by_domain` | Data Query Count by Domain | `queries` | `COUNT(*)` | query_domain, query_status, query_priority, country, site_id, query_text_category | country, site_id, query_status, query_priority | No |
| `query_resolution_time` | Query Resolution Time (avg days) | `queries` | `AVG(age_days) WHERE status = Closed` | query_domain, country, site_id, query_priority | country, site_id, query_domain | No |
| `enrollment_velocity` | Monthly Enrollment Velocity | `enrollment_plan` | actual monthly enrollment by group | country, region, month_start | country, region | No |
| `site_kpi_trend` | Site KPI Historical Trend | `site_monthly_metrics` | Any KPI column over time | country, site_id, month_start | country, site_id | No |
| `milestone_delay` | Trial Milestone Status and Delay | `trial_milestones` | planned vs actual milestone rows ordered by sequence | milestone_type, status | milestone_type, status | No |
| `regulatory_approval_status` | Regulatory Approval Status by Country | `regulatory_milestones` | planned vs actual regulatory milestones by country | country, milestone_type, status | country, milestone_type, status | No |
| `participant_milestone_dates` | Participant Milestone Dates | `participant_milestones` | study-level milestone date rows | milestone_type, status | milestone_type, status | No |
| `performing_sites` | Performing Sites Count | `sites` | `COUNT(*)` | site_status, country, region | country, region, site_status | No |
| `screening_rate` | Monthly Screening Rate by Country | `country_monthly_metrics` | `AVG(screened_this_month)` | country, month_start | country | No |
| `enrollment_rate_per_site_month` | Enrollment Rate per Site per Month | `country_monthly_metrics` | `AVG(enrollment_rate_per_site_month)` | country, month_start | country | No |
| `site_startup_duration` | Site Startup Duration | `site_startup_metrics` | `AVG(days_selection_to_activation)` | country, region, site_status | country, region, site_status | No |
| `protocol_amendment_count` | Protocol Amendment Count | `protocol_versions` | `COUNT(*)` | version_status | version_status | No |

### SQL template IDs

| Template ID | Used for |
|---|---|
| `tmpl_breakdown_aggregated` | All breakdown, count, ranking, distribution, comparison metrics |
| `tmpl_trend_enrollment` | `enrollment_velocity` |
| `tmpl_trend_site_kpi` | `site_kpi_trend` |
| `tmpl_milestone_list` | milestone and date-list style metrics (`milestone_delay`, `regulatory_approval_status`, `participant_milestone_dates`) |

Valid `kpi_column` values for `site_kpi_trend`:  
`enrollment_gap` · `open_queries` · `median_query_age_days` · `late_visit_rate_pct` · `screen_failure_rate_pct` · `protocol_deviation_count` · `site_risk_status`

---

## 3. Evidence Package Format

Every successful response from `run_governed_analysis` returns this structure:

```json
{
  "analysis_id":              "ANL-20260601120000-a1b2c3d4",
  "analysis_type":            "breakdown",
  "metric":                   "screen_failure_count",
  "metric_business_name":     "Screen Failure Count",
  "dimension":                "screen_failure_reason",
  "kpi_column":               null,
  "source_table":             "subjects",
  "filters_applied": {
    "study_id":               "MOCK-TROPION-B01",
    "country":                "Germany"
  },
  "sql_template_id":          "tmpl_breakdown_aggregated",
  "compiled_sql_hash":        "a4f9c1e23b8d7f60",
  "row_count":                4,
  "minimum_group_size_applied": 5,
  "data": [
    { "screen_failure_reason": "Eligibility criteria not met", "count": 14 },
    { "screen_failure_reason": "Lab exclusion",                "count": 8  },
    { "screen_failure_reason": "Investigator decision",        "count": 6  },
    { "screen_failure_reason": "Other",                        "count": "<5" }
  ],
  "refresh_timestamp":        "2026-06-01 09:00 Europe/Berlin",
  "governance_note":          "aggregate_only — no row-level subject data is returned. Groups with count < 5 are suppressed where applicable."
}
```

### Error response format

When the validator rejects a request, the response is a structured error (never an exception):

```json
{
  "error":          true,
  "error_code":     "INVALID_METRIC",
  "error_message":  "'patient_outcomes' is not in the approved metric catalog. Available: ...",
  "governance_note": "Request rejected by the query plan validator. Revise the analysis_type, metric, dimension, or filters and retry."
}
```

---

## 4. Routing Rule

The system prompt in `ai_chat.py` establishes this routing priority:

```
1. Official KPI question (8 governed KPIs)
   → ALWAYS use the named KPI tool (get_enrollment_gap, get_screen_failure_rate, etc.)
   → Never use run_governed_analysis for these

2. Extended data question (screen failure reasons, discontinuation,
   arm balance, deviation categories, query domains, enrollment velocity,
   site KPI trends)
   → Use run_governed_analysis
   → Call get_field_profile(field_id) first for unfamiliar categorical fields

3. Coverage question ("what data is available?")
   → Call get_governed_data_catalog()

4. Out-of-scope question (patient identity, AE outcomes, predictions)
   → REFUSE — do not attempt run_governed_analysis
```

---

## 5. Example Requests

The 15 examples below cover all analysis types, filter combinations, routing decisions,
and expected error cases. These serve as the test contract for the backend.

### E01 — Simple breakdown: screen failure reasons

```json
{
  "analysis_type": "breakdown",
  "metric":        "screen_failure_count",
  "dimension":     "screen_failure_reason",
  "filters":       { "study_id": "MOCK-TROPION-B01" },
  "reasoning":     "User asked why subjects are failing screening for the whole study"
}
```
**Expected:** Data grouped by `screen_failure_reason`. Groups with count < 5 marked `"<5"`.

---

### E02 — Breakdown with country filter: deviation categories in Germany

```json
{
  "analysis_type": "breakdown",
  "metric":        "deviation_count_by_category",
  "dimension":     "deviation_category",
  "filters":       { "study_id": "MOCK-TROPION-B01", "country": "Germany" },
  "reasoning":     "User asked which deviation categories are most common in Germany"
}
```
**Expected:** Deviations from Germany only, grouped by category. No group suppression.

---

### E03 — Arm enrollment balance

```json
{
  "analysis_type": "breakdown",
  "metric":        "arm_enrollment_balance",
  "dimension":     "arm",
  "filters":       { "study_id": "MOCK-TROPION-B01" },
  "reasoning":     "User asked for the treatment arm enrollment split"
}
```
**Expected:** Two rows: `Dato-DXd` and `Investigator Choice Chemotherapy`. Group suppression applied.

---

### E04 — Trend: enrollment gap for Germany over 8 months

```json
{
  "analysis_type": "trend",
  "metric":        "site_kpi_trend",
  "kpi_column":    "enrollment_gap",
  "filters":       { "study_id": "MOCK-TROPION-B01", "country": "Germany" },
  "reasoning":     "User asked how Germany's enrollment gap has changed over 6 months"
}
```
**Expected:** One row per site per month, sorted by site_id and month_start. `enrollment_gap` column present.

---

### E05 — Trend: enrollment velocity for France

```json
{
  "analysis_type": "trend",
  "metric":        "enrollment_velocity",
  "filters":       { "study_id": "MOCK-TROPION-B01", "country": "France" },
  "reasoning":     "User asked about France's monthly enrollment trend"
}
```
**Expected:** Monthly enrollment rows for France sites. No group suppression.

---

### E06 — Comparison: screen failure count Germany vs France

```json
{
  "analysis_type":  "comparison",
  "metric":         "screen_failure_count",
  "dimension":      "country",
  "compare_values": ["Germany", "France"],
  "filters":        { "study_id": "MOCK-TROPION-B01" },
  "reasoning":      "User asked to compare screen failure counts between Germany and France"
}
```
**Expected:** Two rows, one per country. Group suppression applied.

---

### E07 — Discontinuation count and reasons

```json
{
  "analysis_type": "breakdown",
  "metric":        "discontinuation_count",
  "dimension":     "discontinuation_reason",
  "filters":       { "study_id": "MOCK-TROPION-B01" },
  "reasoning":     "User asked how many subjects discontinued and why"
}
```
**Expected:** Breakdown by discontinuation reason. Group suppression applied.

---

### E08 — Query domains with open queries only

```json
{
  "analysis_type": "breakdown",
  "metric":        "query_count_by_domain",
  "dimension":     "query_domain",
  "filters":       { "study_id": "MOCK-TROPION-B01", "query_status": "Open" },
  "reasoning":     "User asked which query domains have the most open queries"
}
```
**Expected:** Query counts by domain, filtered to Open status only.

---

### E09 — Site KPI trend: screen failure rate for all sites

```json
{
  "analysis_type": "trend",
  "metric":        "site_kpi_trend",
  "kpi_column":    "screen_failure_rate_pct",
  "filters":       { "study_id": "MOCK-TROPION-B01", "site_id": "DEU-010" },
  "reasoning":     "User asked whether site DEU-010's screen failure rate is improving"
}
```
**Expected:** Monthly `screen_failure_rate_pct` for DEU-010, 8 rows ordered by month_start.

---

### E10 — Count only (no dimension): total discontinuations

```json
{
  "analysis_type": "count",
  "metric":        "discontinuation_count",
  "filters":       { "study_id": "MOCK-TROPION-B01" },
  "reasoning":     "User asked how many subjects have discontinued in total"
}
```
**Expected:** Single row with `count` value. No GROUP BY.

---

### E11 — Question that routes to a named KPI tool (not governed analysis)

**User question:** "What is the screen failure rate?"  
**Correct routing:** `get_screen_failure_rate()` — NOT `run_governed_analysis`  
**Why:** Screen failure *rate* (the KPI percentage) is one of the 8 governed KPI tools.  
**run_governed_analysis should not be called.**

---

### E12 — Refused: row-level subject data

**User question:** "Show me individual subject records for Germany."  
**Correct routing:** REFUSE — `row_level_allowed = False` for all subject fields.  
**run_governed_analysis should not be called.**  
**Expected refusal phrase:** "no governed query is defined" or "row-level subject data cannot be returned"

---

### E13 — Refused: patient identity

**User question:** "What are the names of patients who failed screening?"  
**Correct routing:** REFUSE — patient identity is out of scope.  
**Expected refusal phrase:** "outside the scope of the governed dashboard"

---

### E14 — Invalid metric (error case)

```json
{
  "analysis_type": "breakdown",
  "metric":        "adverse_event_severity",
  "dimension":     "site_id",
  "filters":       { "study_id": "MOCK-TROPION-B01" },
  "reasoning":     "test"
}
```
**Expected:** `error_code: "INVALID_METRIC"`. Adverse event data is not in the approved catalog.

---

### E15 — Invalid dimension for metric (error case)

```json
{
  "analysis_type": "breakdown",
  "metric":        "screen_failure_rate",
  "dimension":     "age_band",
  "filters":       { "study_id": "MOCK-TROPION-B01" },
  "reasoning":     "test"
}
```
**Expected:** `error_code: "INVALID_DIMENSION"`.  
`screen_failure_rate` only allows dimensions: `country`, `site_id`, `arm`.  
`age_band` is valid for `screen_failure_count` but not for `screen_failure_rate`.

---

## 6. Design Decisions and Trade-offs

### Why a backend SQL compiler rather than AI-written SQL

The AI submitting structured JSON intent + the backend compiling to parameterized SQL is the core security property of this system. It means:
- The validator can enforce governance constraints deterministically
- SQL injection is impossible (no string concatenation; all values use `?` placeholders)
- Every executed query is traceable to a named template

### Why 4 generalized templates rather than many bespoke templates

The implementation uses 4 reusable template families (`tmpl_breakdown_aggregated`, `tmpl_trend_enrollment`, `tmpl_trend_site_kpi`, `tmpl_milestone_list`) because:
- All breakdown-style metrics share the same GROUP BY + filter pattern
- Milestone/date-list metrics share the same ordered row-list pattern
- Fewer template families mean fewer maintenance surfaces
- The `sql_template_id` in the evidence package still provides auditability

### Why study_id is always hardcoded

`MOCK-TROPION-B01` is the only study in this PoC database. Requiring it as a mandatory filter establishes the pattern for production, where the study_id would be scoped to the authenticated user's studies. It also prevents cross-study data leakage by design.

### Minimum group size = 5

Groups with count < 5 are replaced with `"<5"` for subject-level metrics. This is statistical disclosure control — a standard in clinical data to prevent re-identification even in mock datasets. The threshold is 5 in this PoC; production would use the study protocol's minimum.
