"""
Workspace data validation for the governed dashboard.

Checks:
  - required CSV files exist
  - required columns exist per table
  - column_policy references valid table/column pairs
  - approved metrics reference valid source tables, dimensions, filters, and KPI columns
"""
from typing import Any, Dict, List


REQUIRED_COLUMNS: Dict[str, List[str]] = {
    "studies": ["study_id"],
    "sites": [
        "study_id", "site_id", "country", "region", "site_status",
        "planned_activation_date", "actual_activation_date", "activation_delay_days",
        "site_target_enrollment", "site_risk_status",
    ],
    "subjects": [
        "study_id", "subject_id_fake", "site_id", "country", "subject_status",
        "screen_date", "screen_failed_flag",
    ],
    "visits": [
        "study_id", "visit_id", "subject_id_fake", "site_id", "country",
        "visit_status", "window_deviation_flag", "missed_visit_flag",
    ],
    "queries": [
        "study_id", "query_id", "site_id", "country", "query_status",
        "query_priority", "query_domain", "age_days",
    ],
    "enrollment_plan": [
        "study_id", "country", "region", "month_start",
        "planned_cumulative_enrollment", "actual_cumulative_enrollment",
        "actual_enrollment_month", "enrollment_gap_cumulative", "country_risk_status",
    ],
    "deviations": [
        "study_id", "site_id", "country", "severity", "deviation_status",
        "deviation_category",
    ],
    "kpi_definitions": ["kpi_name"],
    "site_monthly_metrics": [
        "study_id", "site_id", "country", "month_start", "enrollment_gap",
        "open_queries", "median_query_age_days", "late_visit_rate_pct",
        "screen_failure_rate_pct", "protocol_deviation_count", "site_risk_status",
    ],
    "source_reference": ["source_name", "source_type", "used_for"],
    "ai_tool_test_cases": ["test_id", "user_question", "expected_metric_function", "refusal_expected"],
    "data_dictionary": ["table_name", "column_name"],
    "column_policy": [
        "table_name", "column_name", "business_name", "exposure_status",
        "allowed_operations", "allowed_grain", "row_level_allowed",
        "sensitivity_class", "minimum_group_size", "valid_values_note",
    ],
    "site_master_extended": ["study_id", "site_id", "site_name", "site_selected_date"],
    "trial_milestones": ["study_id", "sequence_number", "milestone_name", "milestone_type", "status", "delay_days"],
    "regulatory_milestones": ["study_id", "country", "milestone_name", "status", "delay_days"],
    "participant_milestones": ["study_id", "milestone_name", "milestone_type", "status"],
    "protocol_versions": ["study_id", "version_number", "amendment_number", "version_status"],
    "study_portfolio": ["study_id", "program", "program_name", "platform"],
    "study_team_assignments": ["study_id", "country", "site_id", "role", "cro_name"],
    "tmf_milestones": ["study_id"],
}


def _view_schema(conn, name: str) -> List[str]:
    return [row[1] for row in conn.execute(f"PRAGMA table_info({name})").fetchall()]


def validate_workspace_assets(
    conn,
    loaded_schemas: Dict[str, List[str]],
    missing_files: List[str],
) -> Dict[str, Any]:
    errors: List[str] = []
    warnings: List[str] = []

    if missing_files:
        for path in missing_files:
            errors.append(f"Missing required CSV file: {path}")

    for table_name, required_cols in REQUIRED_COLUMNS.items():
        actual_cols = loaded_schemas.get(table_name)
        if not actual_cols:
            errors.append(f"Table '{table_name}' was not loaded.")
            continue
        missing_cols = [c for c in required_cols if c not in actual_cols]
        if missing_cols:
            errors.append(f"Table '{table_name}' is missing columns: {', '.join(missing_cols)}")

    view_schemas = {
        "site_startup_metrics": _view_schema(conn, "site_startup_metrics"),
        "country_monthly_metrics": _view_schema(conn, "country_monthly_metrics"),
        "trial_monthly_metrics": _view_schema(conn, "trial_monthly_metrics"),
        "trial_country_monthly_metrics": _view_schema(conn, "trial_country_monthly_metrics"),
    }
    schema_map = {**loaded_schemas, **view_schemas}

    policy_rows = conn.execute(
        "SELECT table_name, column_name FROM column_policy"
    ).fetchall()
    invalid_policy_refs = []
    for table_name, column_name in policy_rows:
        if table_name not in schema_map or column_name not in schema_map[table_name]:
            invalid_policy_refs.append(f"{table_name}.{column_name}")
    if invalid_policy_refs:
        errors.append(
            "column_policy contains invalid references: "
            + ", ".join(sorted(invalid_policy_refs)[:25])
        )

    from .query_engine import APPROVED_METRICS

    for metric_id, cfg in APPROVED_METRICS.items():
        table_name = cfg["source_table"]
        table_schema = schema_map.get(table_name)
        if not table_schema:
            errors.append(f"Metric '{metric_id}' references unknown source table/view '{table_name}'.")
            continue

        for column_name in cfg.get("allowed_dimensions", []):
            if column_name not in table_schema:
                errors.append(
                    f"Metric '{metric_id}' allows dimension '{column_name}' "
                    f"which is not present in '{table_name}'."
                )
        for column_name in cfg.get("allowed_filters", set()):
            if column_name not in table_schema:
                errors.append(
                    f"Metric '{metric_id}' allows filter '{column_name}' "
                    f"which is not present in '{table_name}'."
                )
        for column_name in cfg.get("kpi_columns", []):
            if column_name not in table_schema:
                errors.append(
                    f"Metric '{metric_id}' allows kpi_column '{column_name}' "
                    f"which is not present in '{table_name}'."
                )

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "checked_tables": len(loaded_schemas),
        "checked_views": len(view_schemas),
        "checked_metrics": len(APPROVED_METRICS),
        "missing_files": missing_files,
    }
