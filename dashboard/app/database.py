"""
Loads all CSV mock data into an in-memory SQLite database at startup.
Also creates four derived views after CSV loading.
All queries in this app go through query_db() — no raw CSV reads at runtime.
"""
import sqlite3
import pandas as pd
from pathlib import Path
from typing import Optional, List, Dict, Any
from .validation import validate_workspace_assets

DATA_DIR = Path(__file__).parent.parent.parent / "clinical_trial_mock_poc_csv"

CSV_TABLES = [
    # Core operational tables
    "studies", "sites", "subjects", "visits", "queries",
    "enrollment_plan", "deviations", "kpi_definitions",
    "site_monthly_metrics", "source_reference", "ai_tool_test_cases",
    "data_dictionary", "column_policy",
    # Expanded domain tables
    "site_master_extended", "trial_milestones", "regulatory_milestones",
    "participant_milestones", "protocol_versions", "study_portfolio",
    "study_team_assignments", "tmf_milestones",
]

_conn: Optional[sqlite3.Connection] = None
_validation_report: Optional[Dict[str, Any]] = None


def get_connection() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = _build_db()
    return _conn


def _build_db() -> sqlite3.Connection:
    global _validation_report
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    loaded_schemas: Dict[str, List[str]] = {}
    missing_files: List[str] = []

    for table in CSV_TABLES:
        csv_path = DATA_DIR / f"{table}.csv"
        if csv_path.exists():
            df = pd.read_csv(csv_path)
            loaded_schemas[table] = list(df.columns)
            df.to_sql(table, conn, if_exists="replace", index=False)
            print(f"  Loaded {table}: {len(df)} rows")
        else:
            missing_files.append(str(csv_path))
            print(f"  ERROR: {csv_path} not found")

    _create_views(conn)
    _validation_report = validate_workspace_assets(conn, loaded_schemas, missing_files)
    if not _validation_report["valid"]:
        raise RuntimeError(
            "Workspace data validation failed: "
            + "; ".join(_validation_report["errors"][:10])
        )
    print(
        "Validation passed: "
        f"{_validation_report['checked_tables']} tables, "
        f"{_validation_report['checked_views']} views, "
        f"{_validation_report['checked_metrics']} metrics checked."
    )
    print("Database ready.")
    return conn


def _create_views(conn: sqlite3.Connection) -> None:
    """
    Creates four derived views from existing tables.
    Called after all CSVs are loaded — order matters within this function.
    """
    views = [
        # ── site_startup_metrics ──────────────────────────────────────────────
        # Days from site selection to activation, per site.
        (
            "site_startup_metrics",
            """
            SELECT
                s.study_id,
                s.site_id,
                s.country,
                s.region,
                s.site_number,
                sme.site_name,
                sme.city,
                sme.state,
                sme.site_selected_date,
                s.planned_activation_date,
                s.actual_activation_date,
                s.activation_delay_days,
                s.site_status,
                s.site_risk_status,
                CASE
                    WHEN sme.site_selected_date IS NOT NULL
                         AND s.actual_activation_date IS NOT NULL
                    THEN CAST(
                        julianday(s.actual_activation_date) -
                        julianday(sme.site_selected_date)
                    AS INTEGER)
                    ELSE NULL
                END AS days_selection_to_activation
            FROM sites s
            LEFT JOIN site_master_extended sme
                   ON s.site_id = sme.site_id AND s.study_id = sme.study_id
            """,
        ),
        # ── country_monthly_metrics ───────────────────────────────────────────
        # Enrollment rate (p/s/m), screening rate, screen failure rate
        # by country and month, derived from subjects + sites + enrollment_plan.
        (
            "country_monthly_metrics",
            """
            SELECT
                ep.study_id,
                ep.country,
                ep.month_start,
                ep.actual_enrollment_month,
                ep.planned_enrollment_month,
                ep.actual_cumulative_enrollment,
                ep.planned_cumulative_enrollment,
                ep.enrollment_gap_cumulative,
                ep.country_risk_status,
                site_counts.active_sites,
                CASE
                    WHEN site_counts.active_sites > 0
                    THEN ROUND(
                        CAST(ep.actual_enrollment_month AS REAL) / site_counts.active_sites, 2
                    )
                    ELSE NULL
                END AS enrollment_rate_per_site_month,
                screened.screened_this_month,
                sfailed.screen_failures_this_month,
                CASE
                    WHEN screened.screened_this_month > 0
                    THEN ROUND(
                        100.0 * sfailed.screen_failures_this_month /
                        screened.screened_this_month, 1
                    )
                    ELSE NULL
                END AS screen_failure_rate_pct
            FROM enrollment_plan ep
            LEFT JOIN (
                SELECT country, COUNT(DISTINCT site_id) AS active_sites
                FROM sites
                WHERE site_status = 'Activated'
                GROUP BY country
            ) site_counts ON ep.country = site_counts.country
            LEFT JOIN (
                SELECT
                    country,
                    strftime('%Y-%m-01', screen_date) AS month_start,
                    COUNT(*) AS screened_this_month
                FROM subjects
                WHERE screen_date IS NOT NULL
                GROUP BY country, strftime('%Y-%m-01', screen_date)
            ) screened ON ep.country = screened.country AND ep.month_start = screened.month_start
            LEFT JOIN (
                SELECT
                    country,
                    strftime('%Y-%m-01', screen_date) AS month_start,
                    SUM(CASE WHEN screen_failed_flag = 1 THEN 1 ELSE 0 END) AS screen_failures_this_month
                FROM subjects
                WHERE screen_date IS NOT NULL
                GROUP BY country, strftime('%Y-%m-01', screen_date)
            ) sfailed ON ep.country = sfailed.country AND ep.month_start = sfailed.month_start
            """,
        ),
        # ── trial_monthly_metrics ─────────────────────────────────────────────
        # Study-level monthly enrollment rate (p/s/m) and screen failure rate.
        (
            "trial_monthly_metrics",
            """
            SELECT
                ep.study_id,
                ep.month_start,
                SUM(ep.actual_enrollment_month)   AS actual_enrollment_month,
                SUM(ep.planned_enrollment_month)  AS planned_enrollment_month,
                SUM(ep.actual_cumulative_enrollment)  AS actual_cumulative_enrollment,
                SUM(ep.planned_cumulative_enrollment) AS planned_cumulative_enrollment,
                (SELECT COUNT(DISTINCT site_id) FROM sites
                 WHERE site_status = 'Activated' AND study_id = ep.study_id)
                    AS active_sites,
                CASE
                    WHEN (SELECT COUNT(DISTINCT site_id) FROM sites
                          WHERE site_status = 'Activated' AND study_id = ep.study_id) > 0
                    THEN ROUND(
                        CAST(SUM(ep.actual_enrollment_month) AS REAL) /
                        (SELECT COUNT(DISTINCT site_id) FROM sites
                         WHERE site_status = 'Activated' AND study_id = ep.study_id), 2
                    )
                    ELSE NULL
                END AS trial_enrollment_rate_per_site_month
            FROM enrollment_plan ep
            GROUP BY ep.study_id, ep.month_start
            """,
        ),
        # ── trial_country_monthly_metrics ─────────────────────────────────────
        # Full country KPI view — joins country_monthly_metrics with site counts.
        (
            "trial_country_monthly_metrics",
            """
            SELECT
                cmm.*,
                ROUND(
                    100.0 * cmm.actual_cumulative_enrollment /
                    NULLIF(cmm.planned_cumulative_enrollment, 0), 1
                ) AS enrollment_pct_of_plan
            FROM country_monthly_metrics cmm
            """,
        ),
    ]

    for view_name, view_sql in views:
        try:
            conn.execute(f"DROP VIEW IF EXISTS {view_name}")
            conn.execute(f"CREATE VIEW {view_name} AS {view_sql}")
            print(f"  Created view: {view_name}")
        except Exception as exc:
            print(f"  WARNING: could not create view {view_name}: {exc}")


def query_db(sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
    conn = get_connection()
    cursor = conn.execute(sql, params)
    return [dict(row) for row in cursor.fetchall()]


def get_validation_report() -> Dict[str, Any]:
    get_connection()
    return dict(_validation_report or {})
