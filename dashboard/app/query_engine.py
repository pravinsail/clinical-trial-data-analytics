"""
Governed semantic query engine.

The AI submits a structured JSON intent; this module validates it against the
approved metric catalog, compiles deterministic parameterized SQL, executes it,
and returns an evidence package.  The AI never writes or sees SQL.

Entry point: validate_and_run(request_dict) → evidence_package_dict
"""
import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from .database import query_db

STUDY_ID = "MOCK-TROPION-B01"
REFRESH_TIMESTAMP = "2026-06-01 09:00 Europe/Berlin"
MAX_ROWS = 200
MIN_GROUP_SIZE = 5          # suppress subject-level groups smaller than this

# ── Approved metric catalog ───────────────────────────────────────────────────
# Every field is hardcoded. Nothing here can be modified by user input.

APPROVED_METRICS: Dict[str, Dict[str, Any]] = {
    "screen_failure_count": {
        "business_name": "Screen Failure Count",
        "source_table": "subjects",
        "value_expr": "SUM(CASE WHEN screen_failed_flag = 1 THEN 1 ELSE 0 END)",
        "value_alias": "count",
        "base_where": "study_id = ?",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["screen_failure_reason", "country", "site_id", "arm", "age_band", "sex"],
        "allowed_filters": {"country", "site_id", "arm", "subject_status"},
        "default_grain": "study",
        "apply_group_suppression": True,
        "sql_template_id": "tmpl_breakdown_aggregated",
    },
    "screen_failure_rate": {
        "business_name": "Screen Failure Rate (%)",
        "source_table": "subjects",
        "value_expr": "ROUND(100.0 * SUM(CASE WHEN screen_failed_flag = 1 THEN 1 ELSE 0 END) / COUNT(*), 1)",
        "value_alias": "rate_pct",
        "base_where": "study_id = ?",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["country", "site_id", "arm"],
        "allowed_filters": {"country", "site_id"},
        "default_grain": "country",
        "apply_group_suppression": False,
        "sql_template_id": "tmpl_breakdown_aggregated",
    },
    "subject_count_by_status": {
        "business_name": "Subject Count by Status",
        "source_table": "subjects",
        "value_expr": "COUNT(*)",
        "value_alias": "count",
        "base_where": "study_id = ?",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["subject_status", "country", "site_id", "arm", "age_band", "sex"],
        "allowed_filters": {"country", "site_id", "arm", "subject_status"},
        "default_grain": "study",
        "apply_group_suppression": True,
        "sql_template_id": "tmpl_breakdown_aggregated",
    },
    "discontinuation_count": {
        "business_name": "Discontinuation Count",
        "source_table": "subjects",
        "value_expr": "SUM(CASE WHEN discontinuation_flag = 1 THEN 1 ELSE 0 END)",
        "value_alias": "count",
        "base_where": "study_id = ?",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["discontinuation_reason", "country", "site_id", "arm"],
        "allowed_filters": {"country", "site_id", "arm"},
        "default_grain": "study",
        "apply_group_suppression": True,
        "sql_template_id": "tmpl_breakdown_aggregated",
    },
    "arm_enrollment_balance": {
        "business_name": "Arm Enrollment Balance",
        "source_table": "subjects",
        "value_expr": "COUNT(*)",
        "value_alias": "count",
        "base_where": "study_id = ? AND enrolled_date IS NOT NULL",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["arm", "country", "site_id"],
        "allowed_filters": {"country", "site_id"},
        "default_grain": "study",
        "apply_group_suppression": True,
        "sql_template_id": "tmpl_breakdown_aggregated",
    },
    "deviation_count_by_category": {
        "business_name": "Protocol Deviation Count by Category",
        "source_table": "deviations",
        "value_expr": "COUNT(*)",
        "value_alias": "count",
        "base_where": "study_id = ?",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["deviation_category", "severity", "deviation_status", "country", "site_id"],
        "allowed_filters": {"country", "site_id", "severity", "deviation_status"},
        "default_grain": "study",
        "apply_group_suppression": False,
        "sql_template_id": "tmpl_breakdown_aggregated",
    },
    "deviation_aging_open": {
        "business_name": "Open Deviation Aging",
        "source_table": "deviations",
        "value_expr": "COUNT(*)",
        "value_alias": "count",
        "base_where": "study_id = ? AND deviation_status != 'Closed'",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["deviation_category", "severity", "country", "site_id"],
        "allowed_filters": {"country", "site_id", "severity"},
        "default_grain": "study",
        "apply_group_suppression": False,
        "sql_template_id": "tmpl_breakdown_aggregated",
    },
    "query_count_by_domain": {
        "business_name": "Data Query Count by Domain",
        "source_table": "queries",
        "value_expr": "COUNT(*)",
        "value_alias": "count",
        "base_where": "study_id = ?",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["query_domain", "query_status", "query_priority", "country", "site_id", "query_text_category"],
        "allowed_filters": {"country", "site_id", "query_status", "query_priority"},
        "default_grain": "study",
        "apply_group_suppression": False,
        "sql_template_id": "tmpl_breakdown_aggregated",
    },
    "query_resolution_time": {
        "business_name": "Query Resolution Time (avg days)",
        "source_table": "queries",
        "value_expr": "ROUND(AVG(age_days), 1)",
        "value_alias": "avg_days",
        "base_where": "study_id = ? AND query_status = 'Closed'",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["query_domain", "country", "site_id", "query_priority"],
        "allowed_filters": {"country", "site_id", "query_domain"},
        "default_grain": "study",
        "apply_group_suppression": False,
        "sql_template_id": "tmpl_breakdown_aggregated",
    },
    "enrollment_velocity": {
        "business_name": "Monthly Enrollment Velocity",
        "source_table": "enrollment_plan",
        "value_expr": None,
        "value_alias": None,
        "base_where": "study_id = ?",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["country", "region", "month_start"],
        "allowed_filters": {"country", "region"},
        "default_grain": "country",
        "apply_group_suppression": False,
        "sql_template_id": "tmpl_trend_enrollment",
    },
    "site_kpi_trend": {
        "business_name": "Site KPI Historical Trend",
        "source_table": "site_monthly_metrics",
        "value_expr": None,
        "value_alias": None,
        "base_where": "study_id = ?",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["country", "site_id", "month_start"],
        "allowed_filters": {"country", "site_id"},
        "default_grain": "site",
        "apply_group_suppression": False,
        "sql_template_id": "tmpl_trend_site_kpi",
        "kpi_columns": [
            "enrollment_gap", "open_queries", "median_query_age_days",
            "late_visit_rate_pct", "screen_failure_rate_pct",
            "protocol_deviation_count", "site_risk_status",
        ],
    },
    # ── Expanded metrics (Phase expansion) ───────────────────────────────────
    "milestone_delay": {
        "business_name": "Trial Milestone Status and Delay",
        "source_table": "trial_milestones",
        "value_expr": None,
        "value_alias": None,
        "base_where": "study_id = ?",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["milestone_type", "status"],
        "allowed_filters": {"milestone_type", "status"},
        "default_grain": "study",
        "apply_group_suppression": False,
        "sql_template_id": "tmpl_milestone_list",
        "order_col": "sequence_number",
    },
    "regulatory_approval_status": {
        "business_name": "Regulatory Approval Status by Country",
        "source_table": "regulatory_milestones",
        "value_expr": None,
        "value_alias": None,
        "base_where": "study_id = ?",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["country", "milestone_type", "status"],
        "allowed_filters": {"country", "milestone_type", "status"},
        "default_grain": "country",
        "apply_group_suppression": False,
        "sql_template_id": "tmpl_milestone_list",
        "order_col": "country, sequence_number",
    },
    "participant_milestone_dates": {
        "business_name": "Participant Milestone Dates (FPFD / LPFD / LPLV)",
        "source_table": "participant_milestones",
        "value_expr": None,
        "value_alias": None,
        "base_where": "study_id = ?",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["milestone_type", "status"],
        "allowed_filters": {"milestone_type", "status"},
        "default_grain": "study",
        "apply_group_suppression": False,
        "sql_template_id": "tmpl_milestone_list",
        "order_col": "rowid",
    },
    "performing_sites": {
        "business_name": "Performing Sites Count",
        "source_table": "sites",
        "value_expr": "COUNT(*)",
        "value_alias": "count",
        "base_where": "study_id = ?",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["site_status", "country", "region"],
        "allowed_filters": {"country", "region", "site_status"},
        "default_grain": "study",
        "apply_group_suppression": False,
        "sql_template_id": "tmpl_breakdown_aggregated",
    },
    "screening_rate": {
        "business_name": "Monthly Screening Rate by Country",
        "source_table": "country_monthly_metrics",
        "value_expr": "ROUND(AVG(screened_this_month), 1)",
        "value_alias": "avg_screened_per_month",
        "base_where": "study_id = ?",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["country", "month_start"],
        "allowed_filters": {"country"},
        "default_grain": "country",
        "apply_group_suppression": False,
        "sql_template_id": "tmpl_breakdown_aggregated",
    },
    "enrollment_rate_per_site_month": {
        "business_name": "Enrollment Rate (participants per site per month)",
        "source_table": "country_monthly_metrics",
        "value_expr": "ROUND(AVG(enrollment_rate_per_site_month), 2)",
        "value_alias": "avg_enrollment_rate",
        "base_where": "study_id = ?",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["country", "month_start"],
        "allowed_filters": {"country"},
        "default_grain": "country",
        "apply_group_suppression": False,
        "sql_template_id": "tmpl_breakdown_aggregated",
    },
    "site_startup_duration": {
        "business_name": "Site Startup Duration (days from selection to activation)",
        "source_table": "site_startup_metrics",
        "value_expr": "ROUND(AVG(days_selection_to_activation), 0)",
        "value_alias": "avg_days",
        "base_where": "study_id = ?",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["country", "region", "site_status"],
        "allowed_filters": {"country", "region", "site_status"},
        "default_grain": "country",
        "apply_group_suppression": False,
        "sql_template_id": "tmpl_breakdown_aggregated",
    },
    "protocol_amendment_count": {
        "business_name": "Protocol Amendment Count",
        "source_table": "protocol_versions",
        "value_expr": "COUNT(*)",
        "value_alias": "version_count",
        "base_where": "study_id = ?",
        "base_params": [STUDY_ID],
        "allowed_dimensions": ["version_status"],
        "allowed_filters": {"version_status"},
        "default_grain": "study",
        "apply_group_suppression": False,
        "sql_template_id": "tmpl_breakdown_aggregated",
    },
}

ANALYSIS_TYPES = {"breakdown", "ranking", "trend", "count", "distribution", "comparison"}


# ── Validation error ──────────────────────────────────────────────────────────

class ValidationError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


# ── Public entry point ────────────────────────────────────────────────────────

def validate_and_run(request: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate JSON intent → compile SQL → execute → return evidence package.
    Never raises: always returns a dict (error or result).
    """
    try:
        plan = _validate(request)
        sql, params, template_id = _compile(plan)
        rows = _execute(sql, params, plan)
        return _package(plan, rows, template_id, sql, params)
    except ValidationError as exc:
        return {
            "error": True,
            "error_code": exc.code,
            "error_message": exc.message,
            "governance_note": (
                "Request rejected by the query plan validator. "
                "Revise the analysis_type, metric, dimension, or filters and retry."
            ),
        }
    except Exception as exc:
        return {
            "error": True,
            "error_code": "EXECUTION_ERROR",
            "error_message": str(exc),
            "governance_note": "Unexpected execution error.",
        }


def get_metric_catalog() -> Dict[str, Any]:
    """Returns the approved metric catalog (no SQL, no data — schema only)."""
    catalog = [
        {
            "metric_id": mid,
            "business_name": cfg["business_name"],
            "source_table": cfg["source_table"],
            "allowed_dimensions": cfg["allowed_dimensions"],
            "allowed_filters": sorted(cfg["allowed_filters"]),
            "default_grain": cfg["default_grain"],
        }
        for mid, cfg in APPROVED_METRICS.items()
    ]
    return {"metrics": catalog, "total": len(catalog), "refresh_timestamp": REFRESH_TIMESTAMP}


# ── Step 1: Validate ─────────────────────────────────────────────────────────

def _validate(req: Dict[str, Any]) -> Dict[str, Any]:
    analysis_type = req.get("analysis_type", "")
    if analysis_type not in ANALYSIS_TYPES:
        raise ValidationError(
            "INVALID_ANALYSIS_TYPE",
            f"'{analysis_type}' is not a supported analysis_type. "
            f"Choose from: {', '.join(sorted(ANALYSIS_TYPES))}.",
        )

    metric = req.get("metric", "")
    if metric not in APPROVED_METRICS:
        raise ValidationError(
            "INVALID_METRIC",
            f"'{metric}' is not in the approved metric catalog. "
            f"Available: {', '.join(sorted(APPROVED_METRICS))}.",
        )
    cfg = APPROVED_METRICS[metric]

    # study_id mandatory
    filters = req.get("filters") or {}
    if not isinstance(filters, dict):
        raise ValidationError("INVALID_FILTERS", "filters must be a JSON object.")
    if filters.get("study_id") != STUDY_ID:
        raise ValidationError(
            "MISSING_STUDY_FILTER",
            f"filters.study_id must be '{STUDY_ID}'. It is required for every request.",
        )

    # dimension
    dimension = req.get("dimension")
    if dimension is not None:
        if dimension not in cfg["allowed_dimensions"]:
            raise ValidationError(
                "INVALID_DIMENSION",
                f"'{dimension}' is not an allowed dimension for metric '{metric}'. "
                f"Allowed: {', '.join(cfg['allowed_dimensions'])}.",
            )

    # extra filters (column names validated against allowlist; values are parameterized)
    extra_filters = {k: v for k, v in filters.items() if k != "study_id"}
    for col in extra_filters:
        if col not in cfg["allowed_filters"]:
            raise ValidationError(
                "INVALID_FILTER_COLUMN",
                f"Filter column '{col}' is not allowed for metric '{metric}'. "
                f"Allowed filter columns: {', '.join(sorted(cfg['allowed_filters']))}.",
            )

    # kpi_column required for site_kpi_trend
    kpi_column = req.get("kpi_column")
    if metric == "site_kpi_trend":
        if not kpi_column:
            raise ValidationError(
                "MISSING_KPI_COLUMN",
                "kpi_column is required for metric 'site_kpi_trend'. "
                f"Choose from: {', '.join(cfg['kpi_columns'])}.",
            )
        if kpi_column not in cfg["kpi_columns"]:
            raise ValidationError(
                "INVALID_KPI_COLUMN",
                f"'{kpi_column}' is not a valid kpi_column. "
                f"Choose from: {', '.join(cfg['kpi_columns'])}.",
            )

    # comparison requires dimension + compare_values
    compare_values = req.get("compare_values")
    if analysis_type == "comparison":
        if not dimension:
            raise ValidationError("MISSING_DIMENSION", "comparison analysis requires a dimension.")
        if not compare_values or not isinstance(compare_values, list) or len(compare_values) < 2:
            raise ValidationError(
                "MISSING_COMPARE_VALUES",
                "comparison analysis requires compare_values with at least 2 entries.",
            )
        if len(compare_values) > 10:
            raise ValidationError("TOO_MANY_COMPARE_VALUES", "compare_values may not exceed 10 items.")

    limit = min(int(req.get("limit") or 20), MAX_ROWS)

    return {
        "analysis_type": analysis_type,
        "metric": metric,
        "cfg": cfg,
        "dimension": dimension,
        "kpi_column": kpi_column,
        "filters": filters,
        "extra_filters": extra_filters,
        "compare_values": compare_values,
        "limit": limit,
        "order": req.get("order", "desc"),
        "reasoning": str(req.get("reasoning", ""))[:500],
    }


# ── Step 2: Compile SQL ──────────────────────────────────────────────────────

def _compile(plan: Dict[str, Any]) -> Tuple[str, tuple, str]:
    tid = plan["cfg"]["sql_template_id"]
    if tid == "tmpl_breakdown_aggregated":
        return _compile_breakdown(plan)
    elif tid == "tmpl_trend_enrollment":
        return _compile_enrollment_trend(plan)
    elif tid == "tmpl_trend_site_kpi":
        return _compile_site_kpi_trend(plan)
    elif tid == "tmpl_milestone_list":
        return _compile_milestone_list(plan)
    raise ValidationError("UNKNOWN_TEMPLATE", f"Unknown template: {tid}")


def _build_where(cfg: Dict, extra: Dict) -> Tuple[str, List]:
    where = cfg["base_where"]
    params = list(cfg["base_params"])
    for col, val in extra.items():
        where += f" AND {col} = ?"
        params.append(val)
    return where, params


def _compile_breakdown(plan: Dict) -> Tuple[str, tuple, str]:
    cfg = plan["cfg"]
    table = cfg["source_table"]
    val_expr = cfg["value_expr"]
    val_alias = cfg["value_alias"]
    dim = plan["dimension"]
    compare_values = plan.get("compare_values")
    limit = plan["limit"]
    order_dir = "ASC" if plan.get("order") == "asc" else "DESC"

    where, params = _build_where(cfg, plan["extra_filters"])

    if plan["analysis_type"] == "comparison" and compare_values:
        placeholders = ",".join("?" * len(compare_values))
        where += f" AND {dim} IN ({placeholders})"
        params.extend(compare_values)

    if dim:
        sql = (
            f"SELECT {dim}, {val_expr} AS {val_alias} "
            f"FROM {table} "
            f"WHERE {where} "
            f"GROUP BY {dim} "
            f"ORDER BY {val_alias} {order_dir} "
            f"LIMIT ?"
        )
        params.append(limit)
    else:
        # count-only, no dimension
        sql = f"SELECT {val_expr} AS {val_alias} FROM {table} WHERE {where}"

    return sql, tuple(params), "tmpl_breakdown_aggregated"


def _compile_enrollment_trend(plan: Dict) -> Tuple[str, tuple, str]:
    cfg = plan["cfg"]
    dim = plan.get("dimension") or "country"
    where, params = _build_where(cfg, plan["extra_filters"])
    sql = (
        f"SELECT {dim}, month_start, "
        f"actual_enrollment_month, actual_cumulative_enrollment, "
        f"planned_enrollment_month, planned_cumulative_enrollment, "
        f"enrollment_gap_cumulative "
        f"FROM enrollment_plan "
        f"WHERE {where} "
        f"ORDER BY {dim}, month_start"
    )
    return sql, tuple(params), "tmpl_trend_enrollment"


def _compile_milestone_list(plan: Dict) -> Tuple[str, tuple, str]:
    """
    Returns all milestone rows matching the filters — no aggregation.
    Used for trial_milestones, regulatory_milestones, participant_milestones.
    The 'dimension' field in the request acts as an informational filter hint;
    if it matches an allowed_filters key it is applied via extra_filters.
    """
    cfg = plan["cfg"]
    table = cfg["source_table"]
    order_col = cfg.get("order_col", "sequence_number")
    where, params = _build_where(cfg, plan["extra_filters"])
    sql = f"SELECT * FROM {table} WHERE {where} ORDER BY {order_col} LIMIT ?"
    params = list(params)
    params.append(plan["limit"])
    return sql, tuple(params), "tmpl_milestone_list"


def _compile_site_kpi_trend(plan: Dict) -> Tuple[str, tuple, str]:
    cfg = plan["cfg"]
    kpi_col = plan["kpi_column"]
    dim = plan.get("dimension") or "site_id"
    where, params = _build_where(cfg, plan["extra_filters"])

    # Build SELECT cols without duplication
    seen: set = set()
    cols: List[str] = []
    for c in [dim, "country", "month_start", kpi_col]:
        if c not in seen:
            cols.append(c)
            seen.add(c)
    select_str = ", ".join(cols)

    sql = (
        f"SELECT {select_str} "
        f"FROM site_monthly_metrics "
        f"WHERE {where} "
        f"ORDER BY {dim}, month_start"
    )
    return sql, tuple(params), "tmpl_trend_site_kpi"


# ── Step 3: Execute + suppress small groups ──────────────────────────────────

def _execute(sql: str, params: tuple, plan: Dict) -> List[Dict]:
    rows = query_db(sql, params)

    cfg = plan["cfg"]
    if not cfg.get("apply_group_suppression"):
        return rows

    val_alias = cfg.get("value_alias")
    if not val_alias or plan["analysis_type"] in ("trend", "count"):
        return rows

    suppressed = 0
    clean: List[Dict] = []
    for row in rows:
        val = row.get(val_alias)
        if isinstance(val, (int, float)) and val < MIN_GROUP_SIZE:
            row = dict(row)
            row[val_alias] = f"<{MIN_GROUP_SIZE}"
            suppressed += 1
        clean.append(row)

    if suppressed:
        clean.append({"_suppressed_groups": suppressed, "_reason": f"count < {MIN_GROUP_SIZE}"})
    return clean


# ── Step 4: Build evidence package ──────────────────────────────────────────

def _package(
    plan: Dict, rows: List[Dict], template_id: str, sql: str, params: tuple
) -> Dict[str, Any]:
    analysis_id = (
        f"ANL-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        f"-{str(uuid.uuid4())[:8]}"
    )
    sql_hash = hashlib.sha256((sql + str(params)).encode()).hexdigest()[:16]
    data_rows = [r for r in rows if "_suppressed_groups" not in r]

    return {
        "analysis_id": analysis_id,
        "analysis_type": plan["analysis_type"],
        "metric": plan["metric"],
        "metric_business_name": plan["cfg"]["business_name"],
        "dimension": plan.get("dimension"),
        "kpi_column": plan.get("kpi_column"),
        "source_table": plan["cfg"]["source_table"],
        "filters_applied": plan["filters"],
        "sql_template_id": template_id,
        "compiled_sql_hash": sql_hash,
        "row_count": len(data_rows),
        "minimum_group_size_applied": MIN_GROUP_SIZE if plan["cfg"].get("apply_group_suppression") else 0,
        "data": rows,
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "governance_note": (
            "aggregate_only — no row-level subject data is returned. "
            f"Groups with count < {MIN_GROUP_SIZE} are suppressed where applicable."
        ),
    }
