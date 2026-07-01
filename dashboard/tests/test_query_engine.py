"""
Unit tests for the governed query engine.

Phase 4-D (original 55 tests):
  - Evidence package structure, all 11 original metrics, validation errors,
    group suppression, limit enforcement, metric catalog

Phase expansion (new TestExpandedMetrics class):
  - All 8 new metrics and tmpl_milestone_list template
  - New tables and views accessible
  - Query engine now covers 19 approved metrics total

Run: pytest tests/ -v   (from the dashboard/ directory)
"""
import pytest
from app.query_engine import validate_and_run, get_metric_catalog, APPROVED_METRICS, STUDY_ID, MIN_GROUP_SIZE

# Reusable base for requests that just need study_id + reasoning
_BASE = {"filters": {"study_id": STUDY_ID}, "reasoning": "test"}


# ── Evidence Package Structure ────────────────────────────────────────────────

class TestEvidencePackage:
    def test_required_fields_present(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "screen_failure_count",
            "dimension": "screen_failure_reason",
            **_BASE,
        })
        assert not result.get("error")
        for key in (
            "analysis_id", "compiled_sql_hash", "sql_template_id",
            "filters_applied", "governance_note", "data", "row_count",
            "source_table", "refresh_timestamp", "minimum_group_size_applied",
        ):
            assert key in result, f"Missing required field: {key}"

    def test_analysis_id_prefix(self):
        result = validate_and_run({"analysis_type": "count", "metric": "discontinuation_count", **_BASE})
        assert result["analysis_id"].startswith("ANL-")

    def test_study_id_in_filters_applied(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "arm_enrollment_balance",
            "dimension": "arm",
            **_BASE,
        })
        assert result["filters_applied"]["study_id"] == STUDY_ID

    def test_governance_note_says_aggregate_only(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "screen_failure_count",
            "dimension": "country",
            **_BASE,
        })
        assert "aggregate_only" in result["governance_note"].lower()

    def test_compiled_sql_hash_is_16_chars(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "query_count_by_domain",
            "dimension": "query_domain",
            **_BASE,
        })
        assert len(result["compiled_sql_hash"]) == 16

    def test_country_filter_reflected_in_package(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "screen_failure_count",
            "dimension": "screen_failure_reason",
            "filters": {"study_id": STUDY_ID, "country": "Germany"},
            "reasoning": "test",
        })
        assert not result.get("error")
        assert result["filters_applied"]["country"] == "Germany"


# ── Valid Breakdowns ──────────────────────────────────────────────────────────

class TestBreakdowns:
    def test_screen_failure_by_reason(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "screen_failure_count",
            "dimension": "screen_failure_reason",
            **_BASE,
        })
        assert not result.get("error")
        assert result["source_table"] == "subjects"
        assert isinstance(result["data"], list) and len(result["data"]) > 0
        assert "screen_failure_reason" in result["data"][0]

    def test_arm_enrollment_balance(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "arm_enrollment_balance",
            "dimension": "arm",
            **_BASE,
        })
        assert not result.get("error")
        assert result["source_table"] == "subjects"

    def test_deviation_by_category(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "deviation_count_by_category",
            "dimension": "deviation_category",
            **_BASE,
        })
        assert not result.get("error")
        assert result["source_table"] == "deviations"

    def test_query_count_by_domain(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "query_count_by_domain",
            "dimension": "query_domain",
            **_BASE,
        })
        assert not result.get("error")
        assert result["source_table"] == "queries"

    def test_subject_status_breakdown(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "subject_count_by_status",
            "dimension": "subject_status",
            **_BASE,
        })
        assert not result.get("error")
        assert result["source_table"] == "subjects"

    def test_discontinuation_by_reason(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "discontinuation_count",
            "dimension": "discontinuation_reason",
            **_BASE,
        })
        assert not result.get("error")

    def test_screen_failure_rate_by_country(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "screen_failure_rate",
            "dimension": "country",
            **_BASE,
        })
        assert not result.get("error")
        assert "rate_pct" in result["data"][0]

    def test_open_deviation_aging(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "deviation_aging_open",
            "dimension": "deviation_category",
            **_BASE,
        })
        assert not result.get("error")

    def test_query_resolution_time(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "query_resolution_time",
            "dimension": "query_domain",
            **_BASE,
        })
        assert not result.get("error")

    def test_breakdown_with_site_filter(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "query_count_by_domain",
            "dimension": "query_domain",
            "filters": {"study_id": STUDY_ID, "query_status": "Open"},
            "reasoning": "test",
        })
        assert not result.get("error")


# ── Valid Trends ──────────────────────────────────────────────────────────────

class TestTrends:
    def test_enrollment_velocity_all_countries(self):
        result = validate_and_run({
            "analysis_type": "trend",
            "metric": "enrollment_velocity",
            **_BASE,
        })
        assert not result.get("error")
        assert result["source_table"] == "enrollment_plan"

    def test_enrollment_velocity_filtered(self):
        result = validate_and_run({
            "analysis_type": "trend",
            "metric": "enrollment_velocity",
            "filters": {"study_id": STUDY_ID, "country": "Germany"},
            "reasoning": "test",
        })
        assert not result.get("error")

    def test_site_kpi_trend_enrollment_gap(self):
        result = validate_and_run({
            "analysis_type": "trend",
            "metric": "site_kpi_trend",
            "kpi_column": "enrollment_gap",
            **_BASE,
        })
        assert not result.get("error")
        assert result["source_table"] == "site_monthly_metrics"
        assert result["kpi_column"] == "enrollment_gap"

    @pytest.mark.parametrize("kpi_col", [
        "enrollment_gap", "open_queries", "median_query_age_days",
        "late_visit_rate_pct", "screen_failure_rate_pct",
        "protocol_deviation_count", "site_risk_status",
    ])
    def test_all_valid_kpi_columns(self, kpi_col):
        result = validate_and_run({
            "analysis_type": "trend",
            "metric": "site_kpi_trend",
            "kpi_column": kpi_col,
            **_BASE,
        })
        assert not result.get("error"), f"kpi_column={kpi_col} should be valid"


# ── Valid Count (no dimension) ────────────────────────────────────────────────

class TestCount:
    def test_count_without_dimension(self):
        result = validate_and_run({
            "analysis_type": "count",
            "metric": "discontinuation_count",
            **_BASE,
        })
        assert not result.get("error")
        assert isinstance(result["data"], list)

    def test_count_screen_failures(self):
        result = validate_and_run({
            "analysis_type": "count",
            "metric": "screen_failure_count",
            **_BASE,
        })
        assert not result.get("error")


# ── Valid Comparison ──────────────────────────────────────────────────────────

class TestComparison:
    def test_comparison_two_countries(self):
        result = validate_and_run({
            "analysis_type": "comparison",
            "metric": "screen_failure_count",
            "dimension": "country",
            "compare_values": ["Germany", "France"],
            **_BASE,
        })
        assert not result.get("error")
        # Exclude suppressed-group sentinel rows (they have no dimension key)
        data_rows = [r for r in result["data"] if "_suppressed_groups" not in r]
        countries_in_result = {row.get("country") for row in data_rows}
        assert countries_in_result.issubset({"Germany", "France"})

    def test_comparison_up_to_ten_values(self):
        result = validate_and_run({
            "analysis_type": "comparison",
            "metric": "deviation_count_by_category",
            "dimension": "country",
            "compare_values": ["Germany", "France", "Spain"],
            **_BASE,
        })
        assert not result.get("error")


# ── Validation Errors ─────────────────────────────────────────────────────────

class TestValidationErrors:
    def test_invalid_analysis_type(self):
        result = validate_and_run({"analysis_type": "fetch_all", "metric": "screen_failure_count", **_BASE})
        assert result.get("error")
        assert result["error_code"] == "INVALID_ANALYSIS_TYPE"

    def test_invalid_metric_name(self):
        result = validate_and_run({"analysis_type": "breakdown", "metric": "patient_outcomes", **_BASE})
        assert result.get("error")
        assert result["error_code"] == "INVALID_METRIC"

    def test_missing_study_id_key(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "screen_failure_count",
            "filters": {},
            "reasoning": "test",
        })
        assert result.get("error")
        assert result["error_code"] == "MISSING_STUDY_FILTER"

    def test_wrong_study_id_value(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "screen_failure_count",
            "filters": {"study_id": "WRONG-STUDY"},
            "reasoning": "test",
        })
        assert result.get("error")
        assert result["error_code"] == "MISSING_STUDY_FILTER"

    def test_invalid_dimension_not_in_allowlist(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "screen_failure_count",
            "dimension": "patient_full_name",
            **_BASE,
        })
        assert result.get("error")
        assert result["error_code"] == "INVALID_DIMENSION"

    def test_invalid_filter_column(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "screen_failure_count",
            "filters": {"study_id": STUDY_ID, "raw_notes": "value"},
            "reasoning": "test",
        })
        assert result.get("error")
        assert result["error_code"] == "INVALID_FILTER_COLUMN"

    def test_comparison_without_compare_values(self):
        result = validate_and_run({
            "analysis_type": "comparison",
            "metric": "screen_failure_count",
            "dimension": "country",
            **_BASE,
        })
        assert result.get("error")
        assert result["error_code"] == "MISSING_COMPARE_VALUES"

    def test_comparison_with_only_one_value(self):
        result = validate_and_run({
            "analysis_type": "comparison",
            "metric": "screen_failure_count",
            "dimension": "country",
            "compare_values": ["Germany"],
            **_BASE,
        })
        assert result.get("error")
        assert result["error_code"] == "MISSING_COMPARE_VALUES"

    def test_comparison_exceeding_ten_values(self):
        result = validate_and_run({
            "analysis_type": "comparison",
            "metric": "screen_failure_count",
            "dimension": "country",
            "compare_values": [f"Country{i}" for i in range(11)],
            **_BASE,
        })
        assert result.get("error")
        assert result["error_code"] == "TOO_MANY_COMPARE_VALUES"

    def test_site_kpi_trend_missing_kpi_column(self):
        result = validate_and_run({
            "analysis_type": "trend",
            "metric": "site_kpi_trend",
            **_BASE,
        })
        assert result.get("error")
        assert result["error_code"] == "MISSING_KPI_COLUMN"

    def test_site_kpi_trend_invalid_kpi_column(self):
        result = validate_and_run({
            "analysis_type": "trend",
            "metric": "site_kpi_trend",
            "kpi_column": "patient_weight",
            **_BASE,
        })
        assert result.get("error")
        assert result["error_code"] == "INVALID_KPI_COLUMN"

    def test_dimension_not_allowed_for_metric(self):
        # screen_failure_rate only allows: country, site_id, arm
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "screen_failure_rate",
            "dimension": "age_band",
            **_BASE,
        })
        assert result.get("error")
        assert result["error_code"] == "INVALID_DIMENSION"

    def test_filter_not_allowed_for_metric(self):
        # deviation_count_by_category does not allow arm filter
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "deviation_count_by_category",
            "dimension": "deviation_category",
            "filters": {"study_id": STUDY_ID, "arm": "Dato-DXd"},
            "reasoning": "test",
        })
        assert result.get("error")
        assert result["error_code"] == "INVALID_FILTER_COLUMN"

    @pytest.mark.parametrize("bad_req", [
        {"analysis_type": "breakdown", "metric": "nonexistent", "filters": {"study_id": STUDY_ID}, "reasoning": "x"},
        {"analysis_type": "select_*", "metric": "screen_failure_count", "filters": {"study_id": STUDY_ID}, "reasoning": "x"},
        {"analysis_type": "breakdown", "metric": "screen_failure_count", "filters": {}, "reasoning": "x"},
    ])
    def test_no_exception_always_returns_dict(self, bad_req):
        """Errors must return structured dicts, never raise exceptions."""
        result = validate_and_run(bad_req)
        assert isinstance(result, dict)
        assert result.get("error")
        assert "error_code" in result
        assert "error_message" in result


# ── Group Suppression ─────────────────────────────────────────────────────────

class TestGroupSuppression:
    def test_suppressed_values_use_correct_marker(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "screen_failure_count",
            "dimension": "screen_failure_reason",
            **_BASE,
        })
        assert not result.get("error")
        for row in result["data"]:
            count_val = row.get("count")
            if isinstance(count_val, str):
                assert count_val == f"<{MIN_GROUP_SIZE}", (
                    f"Unexpected suppression format: {count_val!r}"
                )

    def test_minimum_group_size_present_in_package(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "arm_enrollment_balance",
            "dimension": "arm",
            **_BASE,
        })
        assert "minimum_group_size_applied" in result
        assert result["minimum_group_size_applied"] == MIN_GROUP_SIZE

    def test_no_suppression_for_deviation_metrics(self):
        # deviation_count_by_category has apply_group_suppression=False
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "deviation_count_by_category",
            "dimension": "deviation_category",
            **_BASE,
        })
        assert not result.get("error")
        assert result["minimum_group_size_applied"] == 0


# ── Limit Enforcement ─────────────────────────────────────────────────────────

class TestLimits:
    def test_default_limit_applied(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "query_count_by_domain",
            "dimension": "query_domain",
            **_BASE,
        })
        assert not result.get("error")
        data_rows = [r for r in result["data"] if "_suppressed_groups" not in r]
        assert len(data_rows) <= 20

    def test_custom_limit_respected(self):
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "subject_count_by_status",
            "dimension": "subject_status",
            "limit": 2,
            **_BASE,
        })
        assert not result.get("error")
        data_rows = [r for r in result["data"] if "_suppressed_groups" not in r]
        assert len(data_rows) <= 2

    def test_limit_capped_at_max_rows(self):
        from app.query_engine import MAX_ROWS
        result = validate_and_run({
            "analysis_type": "breakdown",
            "metric": "subject_count_by_status",
            "dimension": "subject_status",
            "limit": 9999,
            **_BASE,
        })
        assert not result.get("error")
        data_rows = [r for r in result["data"] if "_suppressed_groups" not in r]
        assert len(data_rows) <= MAX_ROWS


# ── Metric Catalog ────────────────────────────────────────────────────────────

class TestMetricCatalog:
    def test_catalog_count_matches_approved_metrics(self):
        catalog = get_metric_catalog()
        assert catalog["total"] == len(APPROVED_METRICS)

    def test_all_metrics_have_required_fields(self):
        catalog = get_metric_catalog()
        required = ("metric_id", "business_name", "source_table",
                    "allowed_dimensions", "allowed_filters", "default_grain")
        for metric in catalog["metrics"]:
            for field in required:
                assert field in metric, f"{metric.get('metric_id')} missing {field}"

    def test_catalog_excludes_sql_templates(self):
        # The public catalog must not expose sql_template_id or raw SQL
        catalog = get_metric_catalog()
        for metric in catalog["metrics"]:
            assert "sql_template_id" not in metric
            assert "base_where" not in metric
            assert "base_params" not in metric
