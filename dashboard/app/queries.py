"""
Pre-approved query functions — the ONLY way the AI can access data.
Each function implements exactly one KPI as defined in kpi_definitions.csv.
Returns structured dicts with: data, kpi_definition, source_tables, refresh_timestamp, filters_applied.
"""
import statistics
from typing import Optional, Dict, Any, List
from .database import query_db, get_validation_report

REFRESH_TIMESTAMP = "2026-06-01 09:00 Europe/Berlin"
STUDY_ID = "MOCK-TROPION-B01"


def _kpi_def(name: str) -> Dict:
    rows = query_db("SELECT * FROM kpi_definitions WHERE kpi_name = ?", (name,))
    return rows[0] if rows else {}


# ── KPI 1: Enrollment Gap ────────────────────────────────────────────────────

def get_enrollment_gap(
    month: Optional[str] = None,
    country: Optional[str] = None,
) -> Dict[str, Any]:
    """Actual minus planned cumulative enrollment. Negative = behind plan."""
    if month is None:
        month = "2026-05-01"

    base_sql = """
        SELECT country, region, month_start,
               planned_cumulative_enrollment, actual_cumulative_enrollment,
               enrollment_gap_cumulative, country_risk_status
        FROM enrollment_plan
        WHERE study_id = ? AND month_start = ?
    """
    params: tuple = (STUDY_ID, month)

    if country:
        base_sql += " AND country = ?"
        params = params + (country,)

    base_sql += " ORDER BY enrollment_gap_cumulative ASC"
    rows = query_db(base_sql, params)

    return {
        "kpi": "Enrollment Gap",
        "kpi_definition": _kpi_def("Enrollment Gap"),
        "month": month,
        "data": rows,
        "source_tables": ["enrollment_plan"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"study_id": STUDY_ID, "month_start": month, "country": country},
    }


# ── KPI 2: Open Query Count ──────────────────────────────────────────────────

def get_open_query_count(
    site_id: Optional[str] = None,
    country: Optional[str] = None,
) -> Dict[str, Any]:
    """Count of queries where status is Open, Answered, or Requires Site Response."""
    base_sql = """
        SELECT q.site_id, s.country, s.site_number,
               COUNT(q.query_id) AS open_query_count,
               COUNT(CASE WHEN q.query_priority = 'High' THEN 1 END) AS high_priority_count
        FROM queries q
        JOIN sites s ON q.site_id = s.site_id
        WHERE q.query_status != 'Closed'
    """
    params: tuple = ()

    if site_id:
        base_sql += " AND q.site_id = ?"
        params = (site_id,)
    elif country:
        base_sql += " AND q.country = ?"
        params = (country,)

    base_sql += " GROUP BY q.site_id, s.country, s.site_number ORDER BY open_query_count DESC"
    rows = query_db(base_sql, params)

    return {
        "kpi": "Open Query Count",
        "kpi_definition": _kpi_def("Open Query Count"),
        "total_open": sum(r["open_query_count"] for r in rows),
        "data": rows,
        "source_tables": ["queries", "sites"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"query_status": "!= Closed", "site_id": site_id, "country": country},
    }


# ── KPI 3: Median Query Age ──────────────────────────────────────────────────

def get_median_query_age(
    site_id: Optional[str] = None,
    country: Optional[str] = None,
) -> Dict[str, Any]:
    """Median age_days of unresolved queries per site. SQLite lacks MEDIAN so computed in Python."""
    base_sql = """
        SELECT q.site_id, s.country, q.age_days
        FROM queries q
        JOIN sites s ON q.site_id = s.site_id
        WHERE q.query_status != 'Closed'
    """
    params: tuple = ()

    if site_id:
        base_sql += " AND q.site_id = ?"
        params = (site_id,)
    elif country:
        base_sql += " AND q.country = ?"
        params = (country,)

    raw = query_db(base_sql, params)

    # Aggregate per site
    site_map: Dict[str, Dict] = {}
    for r in raw:
        key = r["site_id"]
        if key not in site_map:
            site_map[key] = {"site_id": r["site_id"], "country": r["country"], "ages": []}
        site_map[key]["ages"].append(r["age_days"])

    result: List[Dict] = []
    for val in site_map.values():
        ages = val["ages"]
        med = round(statistics.median(ages), 1) if ages else 0
        rag = "Red" if med > 30 else ("Yellow" if med > 15 else "Green")
        result.append({
            "site_id": val["site_id"],
            "country": val["country"],
            "open_query_count": len(ages),
            "median_query_age_days": med,
            "rag_status": rag,
        })

    result.sort(key=lambda x: x["median_query_age_days"], reverse=True)

    all_ages = [r["age_days"] for r in raw]
    overall_median = round(statistics.median(all_ages), 1) if all_ages else 0

    return {
        "kpi": "Median Query Age",
        "kpi_definition": _kpi_def("Median Query Age"),
        "overall_median_days": overall_median,
        "data": result,
        "source_tables": ["queries", "sites"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"query_status": "!= Closed", "site_id": site_id, "country": country},
    }


# ── KPI 4: Screen Failure Rate ───────────────────────────────────────────────

def get_screen_failure_rate(
    country: Optional[str] = None,
    site_id: Optional[str] = None,
) -> Dict[str, Any]:
    """screen_failed_flag=True / total screened subjects."""
    if site_id:
        grain = "site_id, country"
        where = "WHERE site_id = ?"
        params: tuple = (site_id,)
    elif country:
        grain = "site_id, country"
        where = "WHERE country = ?"
        params = (country,)
    else:
        grain = "country"
        where = ""
        params = ()

    # Pandas writes CSV booleans as SQLite integer 0/1 (not 'True'/'False' strings)
    rows = query_db(f"""
        SELECT {grain},
               COUNT(*) AS total_screened,
               SUM(CASE WHEN screen_failed_flag = 1 THEN 1 ELSE 0 END) AS screen_failures
        FROM subjects
        {where}
        GROUP BY {grain}
    """, params)

    result: List[Dict] = []
    for r in rows:
        rate = round(100.0 * r["screen_failures"] / r["total_screened"], 1) if r["total_screened"] > 0 else 0.0
        rag = "Red" if rate > 18 else ("Yellow" if rate >= 12 else "Green")
        row = dict(r)
        row["failure_rate_pct"] = rate
        row["rag_status"] = rag
        result.append(row)

    result.sort(key=lambda x: x["failure_rate_pct"], reverse=True)

    total_screened = sum(r["total_screened"] for r in rows)
    total_failed = sum(r["screen_failures"] for r in rows)
    overall = round(100.0 * total_failed / total_screened, 1) if total_screened > 0 else 0.0

    return {
        "kpi": "Screen Failure Rate",
        "kpi_definition": _kpi_def("Screen Failure Rate"),
        "overall_rate_pct": overall,
        "total_screened": total_screened,
        "total_failed": total_failed,
        "data": result,
        "source_tables": ["subjects"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"country": country, "site_id": site_id},
    }


# ── KPI 5: Activation Delay ──────────────────────────────────────────────────

def get_activation_delay() -> Dict[str, Any]:
    """Actual - planned activation date in days per site."""
    rows = query_db("""
        SELECT site_id, country, region, site_number,
               activation_delay_days, site_risk_status, site_risk_reason, site_status
        FROM sites
        WHERE site_status IN ('Activated', 'Start-up')
        ORDER BY activation_delay_days DESC
    """)

    red = [r for r in rows if r["activation_delay_days"] >= 21]
    yellow = [r for r in rows if 10 <= r["activation_delay_days"] < 21]

    return {
        "kpi": "Activation Delay",
        "kpi_definition": _kpi_def("Activation Delay"),
        "total_sites": len(rows),
        "sites_red_21_plus": len(red),
        "sites_yellow_10_to_20": len(yellow),
        "data": rows,
        "source_tables": ["sites"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"site_status": "Activated or Start-up"},
    }


# ── KPI 6: Late Visit Rate ───────────────────────────────────────────────────

def get_late_visit_rate(
    site_id: Optional[str] = None,
    country: Optional[str] = None,
) -> Dict[str, Any]:
    """(window_deviation OR missed_visit) / completed+missed visits."""
    base_sql = """
        SELECT v.site_id, s.country,
               COUNT(*) AS evaluated_visits,
               SUM(CASE WHEN v.window_deviation_flag = 1 OR v.missed_visit_flag = 1
                        THEN 1 ELSE 0 END) AS non_compliant
        FROM visits v
        JOIN sites s ON v.site_id = s.site_id
        WHERE v.visit_status != 'Planned'
    """
    params: tuple = ()

    if site_id:
        base_sql += " AND v.site_id = ?"
        params = (site_id,)
    elif country:
        base_sql += " AND v.country = ?"
        params = (country,)

    base_sql += " GROUP BY v.site_id, s.country"
    rows = query_db(base_sql, params)

    result: List[Dict] = []
    for r in rows:
        rate = round(100.0 * r["non_compliant"] / r["evaluated_visits"], 1) if r["evaluated_visits"] > 0 else 0.0
        rag = "Red" if rate > 15 else ("Yellow" if rate >= 8 else "Green")
        row = dict(r)
        row["late_rate_pct"] = rate
        row["rag_status"] = rag
        result.append(row)

    result.sort(key=lambda x: x["late_rate_pct"], reverse=True)

    total_eval = sum(r["evaluated_visits"] for r in rows)
    total_nc = sum(r["non_compliant"] for r in rows)
    overall = round(100.0 * total_nc / total_eval, 1) if total_eval > 0 else 0.0

    return {
        "kpi": "Late Visit Rate",
        "kpi_definition": _kpi_def("Late Visit Rate"),
        "overall_late_rate_pct": overall,
        "total_evaluated_visits": total_eval,
        "data": result,
        "source_tables": ["visits", "sites"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"visit_status": "!= Planned", "site_id": site_id, "country": country},
    }


# ── KPI 7: Protocol Deviation Count ─────────────────────────────────────────

def get_deviation_count(
    site_id: Optional[str] = None,
    country: Optional[str] = None,
) -> Dict[str, Any]:
    """Count of deviations by severity and status per site."""
    base_sql = """
        SELECT site_id, country,
               COUNT(*) AS deviation_count,
               SUM(CASE WHEN severity = 'Critical' THEN 1 ELSE 0 END) AS critical_count,
               SUM(CASE WHEN severity = 'Major'    THEN 1 ELSE 0 END) AS major_count,
               SUM(CASE WHEN severity = 'Minor'    THEN 1 ELSE 0 END) AS minor_count,
               SUM(CASE WHEN deviation_status = 'Closed' THEN 1 ELSE 0 END) AS closed_count
        FROM deviations
    """
    params: tuple = ()
    where = []

    if site_id:
        where.append("site_id = ?")
        params = (site_id,)
    elif country:
        where.append("country = ?")
        params = (country,)

    if where:
        base_sql += " WHERE " + " AND ".join(where)
    base_sql += " GROUP BY site_id, country"

    rows = query_db(base_sql, params)
    rows.sort(key=lambda x: (x["critical_count"], x["deviation_count"]), reverse=True)

    return {
        "kpi": "Protocol Deviation Count",
        "kpi_definition": _kpi_def("Protocol Deviation Count"),
        "total_deviations": sum(r["deviation_count"] for r in rows),
        "total_critical": sum(r["critical_count"] for r in rows),
        "total_major": sum(r["major_count"] for r in rows),
        "data": rows,
        "source_tables": ["deviations"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"site_id": site_id, "country": country},
    }


# ── KPI 8: Data Freshness / Metadata ────────────────────────────────────────

def get_dataset_metadata() -> Dict[str, Any]:
    """Returns study metadata, refresh timestamp, row counts, and approved sources."""
    study = query_db("SELECT * FROM studies LIMIT 1")
    sources = query_db("SELECT source_name, source_type, url, used_for FROM source_reference")

    row_counts = {}
    for table in ["sites", "subjects", "visits", "queries", "enrollment_plan", "deviations"]:
        cnt = query_db(f"SELECT COUNT(*) AS c FROM {table}")
        row_counts[table] = cnt[0]["c"] if cnt else 0

    return {
        "kpi": "Data Freshness",
        "kpi_definition": _kpi_def("Data Freshness"),
        "study": study[0] if study else {},
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "table_row_counts": row_counts,
        "approved_sources": sources,
        "source_tables": ["studies", "source_reference"],
    }


# ── Utility: KPI Definition Lookup ──────────────────────────────────────────

def get_kpi_definition(kpi_name: Optional[str] = None) -> Dict[str, Any]:
    """Returns the official KPI definition(s) from kpi_definitions table."""
    if kpi_name:
        rows = query_db(
            "SELECT * FROM kpi_definitions WHERE kpi_name LIKE ?",
            (f"%{kpi_name}%",),
        )
    else:
        rows = query_db("SELECT * FROM kpi_definitions")

    return {
        "kpi_definitions": rows,
        "source_tables": ["kpi_definitions"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
    }


# ── Utility: Site Risk Summary ───────────────────────────────────────────────

def get_site_risk_summary(country: Optional[str] = None) -> Dict[str, Any]:
    """Returns site risk status (Red/Yellow/Green) with activation delay and targets."""
    if country:
        rows = query_db("""
            SELECT site_id, country, region, site_number, site_status,
                   activation_delay_days, site_target_enrollment,
                   site_risk_status, site_risk_reason
            FROM sites
            WHERE country = ?
            ORDER BY site_risk_status, activation_delay_days DESC
        """, (country,))
    else:
        rows = query_db("""
            SELECT site_id, country, region, site_number, site_status,
                   activation_delay_days, site_target_enrollment,
                   site_risk_status, site_risk_reason
            FROM sites
            ORDER BY country, site_risk_status, activation_delay_days DESC
        """)

    summary = {
        "Red": len([r for r in rows if r["site_risk_status"] == "Red"]),
        "Yellow": len([r for r in rows if r["site_risk_status"] == "Yellow"]),
        "Green": len([r for r in rows if r["site_risk_status"] == "Green"]),
    }

    return {
        "kpi": "Site Risk Summary",
        "country_filter": country,
        "risk_summary": summary,
        "data": rows,
        "source_tables": ["sites"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
    }


# ── Expanded Query Functions (Phase expansion) ────────────────────────────────

def get_milestone_status(milestone_type: Optional[str] = None) -> Dict[str, Any]:
    """Returns trial milestone plan-vs-actual status, ordered by sequence."""
    sql = "SELECT * FROM trial_milestones WHERE study_id = ?"
    params: tuple = (STUDY_ID,)
    if milestone_type:
        sql += " AND milestone_type = ?"
        params = params + (milestone_type,)
    sql += " ORDER BY sequence_number"
    rows = query_db(sql, params)
    delayed = [r for r in rows if isinstance(r.get("delay_days"), (int, float)) and r["delay_days"] > 0]
    return {
        "kpi": "Milestone Tracking",
        "data": rows,
        "total_milestones": len(rows),
        "delayed_count": len(delayed),
        "source_tables": ["trial_milestones"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"study_id": STUDY_ID, "milestone_type": milestone_type},
    }


def get_regulatory_approval_status(country: Optional[str] = None) -> Dict[str, Any]:
    """Returns CEC and RA submission/approval milestones per country."""
    sql = "SELECT * FROM regulatory_milestones WHERE study_id = ?"
    params: tuple = (STUDY_ID,)
    if country:
        sql += " AND country = ?"
        params = params + (country,)
    sql += " ORDER BY country, sequence_number"
    rows = query_db(sql, params)
    pending = [r for r in rows if r.get("status") != "Completed"]
    return {
        "kpi": "Regulatory Approval Status",
        "data": rows,
        "total_milestones": len(rows),
        "pending_count": len(pending),
        "source_tables": ["regulatory_milestones"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"study_id": STUDY_ID, "country": country},
    }


def get_participant_milestones() -> Dict[str, Any]:
    """Returns FPFD, LPFD, LPLV and other study-level participant milestone dates."""
    rows = query_db(
        "SELECT * FROM participant_milestones WHERE study_id = ? ORDER BY rowid",
        (STUDY_ID,),
    )
    return {
        "kpi": "Participant Milestones",
        "data": rows,
        "source_tables": ["participant_milestones"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"study_id": STUDY_ID},
    }


def get_site_startup_timeline(country: Optional[str] = None) -> Dict[str, Any]:
    """Returns site selection-to-activation duration from the site_startup_metrics view."""
    sql = "SELECT * FROM site_startup_metrics WHERE study_id = ?"
    params: tuple = (STUDY_ID,)
    if country:
        sql += " AND country = ?"
        params = params + (country,)
    sql += " ORDER BY country, site_id"
    rows = query_db(sql, params)
    avg_days = (
        round(sum(r["days_selection_to_activation"] for r in rows
                  if r.get("days_selection_to_activation") is not None)
              / max(1, sum(1 for r in rows if r.get("days_selection_to_activation") is not None)), 1)
        if rows else None
    )
    return {
        "kpi": "Site Startup Duration",
        "overall_avg_days": avg_days,
        "data": rows,
        "source_tables": ["site_startup_metrics", "site_master_extended", "sites"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"study_id": STUDY_ID, "country": country},
    }


def get_protocol_versions() -> Dict[str, Any]:
    """Returns protocol version and amendment history."""
    rows = query_db(
        "SELECT * FROM protocol_versions WHERE study_id = ? ORDER BY version_number",
        (STUDY_ID,),
    )
    amendments = [r for r in rows if r.get("amendment_number", 0) > 0]
    current = next((r for r in rows if r.get("version_status") == "Current"), {})
    return {
        "kpi": "Protocol Amendment Count",
        "amendment_count": len(amendments),
        "current_version": current.get("version_number", "Unknown"),
        "data": rows,
        "source_tables": ["protocol_versions"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"study_id": STUDY_ID},
    }


def get_study_portfolio() -> Dict[str, Any]:
    """Returns study program/platform/portfolio context."""
    rows = query_db(
        "SELECT * FROM study_portfolio WHERE study_id = ?",
        (STUDY_ID,),
    )
    return {
        "kpi": "Study Portfolio Context",
        "data": rows[0] if rows else {},
        "source_tables": ["study_portfolio"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"study_id": STUDY_ID},
    }


def get_screening_metrics(
    country: Optional[str] = None,
    site_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Returns screening counts and screen failure rates using the country_monthly_metrics view."""
    if site_id:
        rows = query_db("""
            SELECT s.country, s.site_id, COUNT(*) AS total_screened,
                   SUM(CASE WHEN screen_failed_flag = 1 THEN 1 ELSE 0 END) AS screen_failures
            FROM subjects s
            WHERE s.study_id = ? AND s.site_id = ?
            GROUP BY s.country, s.site_id
        """, (STUDY_ID, site_id))
    elif country:
        rows = query_db("""
            SELECT country, month_start, screened_this_month,
                   screen_failures_this_month, screen_failure_rate_pct
            FROM country_monthly_metrics
            WHERE study_id = ? AND country = ?
            ORDER BY month_start
        """, (STUDY_ID, country))
    else:
        rows = query_db("""
            SELECT country,
                   SUM(screened_this_month) AS total_screened,
                   SUM(screen_failures_this_month) AS total_screen_failures,
                   ROUND(100.0 * SUM(screen_failures_this_month) /
                         NULLIF(SUM(screened_this_month), 0), 1) AS screen_failure_rate_pct
            FROM country_monthly_metrics
            WHERE study_id = ?
            GROUP BY country
            ORDER BY total_screened DESC
        """, (STUDY_ID,))
    return {
        "kpi": "Screening Metrics",
        "data": rows,
        "source_tables": ["country_monthly_metrics", "subjects"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"study_id": STUDY_ID, "country": country, "site_id": site_id},
    }


def get_milestone_overview() -> Dict[str, Any]:
    """Returns trial milestone summaries plus delayed and upcoming items."""
    rows = query_db(
        "SELECT * FROM trial_milestones WHERE study_id = ? ORDER BY sequence_number",
        (STUDY_ID,),
    )
    status_summary = query_db("""
        SELECT status, COUNT(*) AS count
        FROM trial_milestones
        WHERE study_id = ?
        GROUP BY status
        ORDER BY count DESC
    """, (STUDY_ID,))
    type_summary = query_db("""
        SELECT milestone_type,
               COUNT(*) AS total_count,
               SUM(CASE WHEN delay_days > 0 THEN 1 ELSE 0 END) AS delayed_count
        FROM trial_milestones
        WHERE study_id = ?
        GROUP BY milestone_type
        ORDER BY total_count DESC
    """, (STUDY_ID,))
    delayed = query_db("""
        SELECT milestone_name, milestone_type, status, planned_date, actual_date, delay_days
        FROM trial_milestones
        WHERE study_id = ? AND delay_days > 0
        ORDER BY delay_days DESC, sequence_number
        LIMIT 8
    """, (STUDY_ID,))
    upcoming = query_db("""
        SELECT milestone_name, milestone_type, status, planned_date, actual_date, delay_days
        FROM trial_milestones
        WHERE study_id = ? AND status != 'Completed'
        ORDER BY planned_date
        LIMIT 8
    """, (STUDY_ID,))
    return {
        "kpi": "Milestone Overview",
        "status_summary": status_summary,
        "type_summary": type_summary,
        "delayed": delayed,
        "upcoming": upcoming,
        "data": rows,
        "source_tables": ["trial_milestones"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"study_id": STUDY_ID},
    }


def get_regulatory_overview() -> Dict[str, Any]:
    """Returns country-level regulatory completion and delay summaries."""
    rows = query_db("""
        SELECT country,
               COUNT(*) AS total_milestones,
               SUM(CASE WHEN status = 'Completed' THEN 1 ELSE 0 END) AS completed_milestones,
               SUM(CASE WHEN delay_days > 0 THEN 1 ELSE 0 END) AS delayed_milestones,
               MAX(COALESCE(delay_days, 0)) AS max_delay_days,
               ROUND(AVG(COALESCE(delay_days, 0)), 1) AS avg_delay_days
        FROM regulatory_milestones
        WHERE study_id = ?
        GROUP BY country
        ORDER BY delayed_milestones DESC, max_delay_days DESC, country
    """, (STUDY_ID,))
    delayed_rows = query_db("""
        SELECT country, milestone_name, status, planned_date, actual_date, delay_days
        FROM regulatory_milestones
        WHERE study_id = ? AND delay_days > 0
        ORDER BY delay_days DESC, country, sequence_number
        LIMIT 12
    """, (STUDY_ID,))
    return {
        "kpi": "Regulatory Overview",
        "countries": rows,
        "delayed_items": delayed_rows,
        "source_tables": ["regulatory_milestones"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"study_id": STUDY_ID},
    }


def get_startup_overview() -> Dict[str, Any]:
    """Returns startup duration rollups and longest site activations."""
    averages = query_db("""
        SELECT country,
               COUNT(*) AS site_count,
               ROUND(AVG(days_selection_to_activation), 1) AS avg_days
        FROM site_startup_metrics
        WHERE study_id = ? AND days_selection_to_activation IS NOT NULL
        GROUP BY country
        ORDER BY avg_days DESC, country
    """, (STUDY_ID,))
    longest_sites = query_db("""
        SELECT site_id, site_name, country, region, days_selection_to_activation,
               activation_delay_days, site_risk_status
        FROM site_startup_metrics
        WHERE study_id = ? AND days_selection_to_activation IS NOT NULL
        ORDER BY days_selection_to_activation DESC, activation_delay_days DESC
        LIMIT 8
    """, (STUDY_ID,))
    return {
        "kpi": "Site Startup Overview",
        "averages_by_country": averages,
        "longest_sites": longest_sites,
        "source_tables": ["site_startup_metrics", "site_master_extended", "sites"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"study_id": STUDY_ID},
    }


def get_workspace_validation_status() -> Dict[str, Any]:
    """Returns startup validation status for CSVs, views, and metric contracts."""
    report = get_validation_report()
    return {
        "kpi": "Workspace Validation",
        **report,
        "refresh_timestamp": REFRESH_TIMESTAMP,
    }


def get_executive_summary() -> Dict[str, Any]:
    """Combines current KPI, milestone, startup, and trend signals for an exec readout."""
    latest_month_row = query_db(
        "SELECT MAX(month_start) AS month_start FROM enrollment_plan WHERE study_id = ?",
        (STUDY_ID,),
    )
    latest_month = latest_month_row[0]["month_start"]
    previous_rows = query_db("""
        SELECT month_start
        FROM enrollment_plan
        WHERE study_id = ?
        GROUP BY month_start
        ORDER BY month_start DESC
        LIMIT 2
    """, (STUDY_ID,))
    previous_month = previous_rows[1]["month_start"] if len(previous_rows) > 1 else latest_month

    validation = get_workspace_validation_status()
    milestone = get_milestone_overview()
    startup = get_startup_overview()

    worst_countries = query_db("""
        SELECT country, enrollment_gap_cumulative, country_risk_status
        FROM enrollment_plan
        WHERE study_id = ? AND month_start = ?
        ORDER BY enrollment_gap_cumulative ASC, country
        LIMIT 5
    """, (STUDY_ID, latest_month))

    worsening_countries = query_db("""
        SELECT curr.country,
               curr.enrollment_gap_cumulative AS current_gap,
               prev.enrollment_gap_cumulative AS previous_gap,
               (curr.enrollment_gap_cumulative - prev.enrollment_gap_cumulative) AS gap_delta,
               curr.country_risk_status
        FROM enrollment_plan curr
        JOIN enrollment_plan prev
          ON curr.study_id = prev.study_id
         AND curr.country = prev.country
        WHERE curr.study_id = ?
          AND curr.month_start = ?
          AND prev.month_start = ?
          AND (curr.enrollment_gap_cumulative - prev.enrollment_gap_cumulative) < 0
        ORDER BY gap_delta ASC, curr.country
        LIMIT 5
    """, (STUDY_ID, latest_month, previous_month))

    highest_risk_sites = query_db("""
        SELECT site_id, country, site_risk_status, enrollment_gap, open_queries, median_query_age_days
        FROM site_monthly_metrics
        WHERE study_id = ? AND month_start = ?
        ORDER BY CASE site_risk_status WHEN 'Red' THEN 1 WHEN 'Yellow' THEN 2 ELSE 3 END,
                 enrollment_gap ASC,
                 open_queries DESC
        LIMIT 5
    """, (STUDY_ID, latest_month))

    red_sites_row = query_db("""
        SELECT COUNT(*) AS red_sites
        FROM site_monthly_metrics
        WHERE study_id = ? AND month_start = ? AND site_risk_status = 'Red'
    """, (STUDY_ID, latest_month))
    red_sites = red_sites_row[0]["red_sites"]

    delayed_milestones = milestone["delayed"]
    worst_gap = worst_countries[0]["enrollment_gap_cumulative"] if worst_countries else 0
    max_startup = (
        max((row["days_selection_to_activation"] for row in startup["longest_sites"]), default=0)
        if startup["longest_sites"] else 0
    )

    headline_cards = [
        {
            "label": "Worst Enrollment Gap",
            "value": f"{worst_gap:+d}",
            "detail": f"Latest month {latest_month[:7]} · worst country gap",
            "rag": "Red" if worst_gap <= -8 else ("Yellow" if worst_gap <= -3 else "Green"),
        },
        {
            "label": "Delayed Milestones",
            "value": str(len(delayed_milestones)),
            "detail": "Trial milestones currently behind plan",
            "rag": "Red" if len(delayed_milestones) >= 4 else ("Yellow" if delayed_milestones else "Green"),
        },
        {
            "label": "Red Sites",
            "value": str(red_sites),
            "detail": f"Latest site-month risk snapshot ({latest_month[:7]})",
            "rag": "Red" if red_sites >= 8 else ("Yellow" if red_sites >= 4 else "Green"),
        },
        {
            "label": "Startup Longest",
            "value": f"{int(max_startup)}d" if max_startup else "0d",
            "detail": "Longest site selection-to-activation duration",
            "rag": "Red" if max_startup >= 140 else ("Yellow" if max_startup >= 110 else "Green"),
        },
    ]

    return {
        "kpi": "Executive Summary",
        "latest_month": latest_month,
        "previous_month": previous_month,
        "headline_cards": headline_cards,
        "worst_countries": worst_countries,
        "worsening_countries": worsening_countries,
        "highest_risk_sites": highest_risk_sites,
        "delayed_milestones": delayed_milestones,
        "validation": {
            "valid": validation["valid"],
            "checked_tables": validation["checked_tables"],
            "checked_views": validation["checked_views"],
            "checked_metrics": validation["checked_metrics"],
            "errors": validation["errors"],
        },
        "source_tables": [
            "enrollment_plan", "site_monthly_metrics", "trial_milestones",
            "site_startup_metrics", "column_policy",
        ],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"study_id": STUDY_ID, "latest_month": latest_month, "previous_month": previous_month},
    }


# ── Governed Data Catalog ─────────────────────────────────────────────────────

def get_governed_data_catalog() -> Dict[str, Any]:
    """
    Returns the curated semantic catalog of all fields the AI may reference.
    Hidden and developer_only fields are excluded.
    Also returns the approved metric catalog from query_engine.
    """
    rows = query_db("""
        SELECT table_name, column_name, business_name, exposure_status,
               allowed_operations, allowed_grain, row_level_allowed,
               sensitivity_class, valid_values_note
        FROM column_policy
        WHERE exposure_status NOT IN ('hidden', 'developer_only')
        ORDER BY table_name, column_name
    """)

    catalog: Dict[str, List] = {}
    for row in rows:
        tbl = row["table_name"]
        if tbl not in catalog:
            catalog[tbl] = []
        catalog[tbl].append({
            "column": row["column_name"],
            "business_name": row["business_name"],
            "exposure_status": row["exposure_status"],
            "allowed_operations": row["allowed_operations"],
            "allowed_grain": row["allowed_grain"],
            "row_level_allowed": row["row_level_allowed"],
            "sensitivity_class": row["sensitivity_class"],
            "valid_values_note": row["valid_values_note"],
        })

    from .query_engine import get_metric_catalog
    return {
        "field_catalog": catalog,
        "total_visible_fields": len(rows),
        "hidden_fields_excluded": True,
        "metric_catalog": get_metric_catalog()["metrics"],
        "source": "column_policy",
        "refresh_timestamp": REFRESH_TIMESTAMP,
    }


# ── Field Profile ─────────────────────────────────────────────────────────────

_TABLES_WITH_STUDY_ID = {
    "studies", "sites", "subjects", "visits", "queries",
    "enrollment_plan", "deviations", "site_monthly_metrics",
    # Expanded tables
    "site_master_extended", "trial_milestones", "regulatory_milestones",
    "participant_milestones", "protocol_versions", "study_portfolio",
    "study_team_assignments", "tmf_milestones",
}


def get_field_profile(field_id: str) -> Dict[str, Any]:
    """
    Returns value distribution for a categorical field.
    field_id format: 'table_name.column_name' or just 'column_name'.
    Applies group-size suppression for subject-level fields.
    """
    if "." in field_id:
        table_name, column_name = field_id.split(".", 1)
        policy_rows = query_db(
            "SELECT * FROM column_policy WHERE table_name = ? AND column_name = ?",
            (table_name, column_name),
        )
    else:
        column_name = field_id
        policy_rows = query_db(
            "SELECT * FROM column_policy WHERE column_name = ?",
            (column_name,),
        )

    if not policy_rows:
        return {
            "error": True,
            "message": f"Field '{field_id}' not found in the governed data catalog.",
            "refresh_timestamp": REFRESH_TIMESTAMP,
        }

    policy = policy_rows[0]

    if policy["exposure_status"] in ("hidden", "developer_only"):
        return {
            "error": True,
            "message": f"Field '{field_id}' is not accessible via the governed AI interface.",
            "governance_note": f"exposure_status: {policy['exposure_status']}",
            "refresh_timestamp": REFRESH_TIMESTAMP,
        }

    if policy["valid_values_note"] not in ("categorical_known", "categorical_unknown"):
        return {
            "field_id": field_id,
            "business_name": policy["business_name"],
            "valid_values_note": policy["valid_values_note"],
            "message": (
                f"'{field_id}' is a {policy['valid_values_note']} type; "
                "value enumeration is not applicable."
            ),
            "exposure_status": policy["exposure_status"],
            "allowed_operations": policy["allowed_operations"],
            "refresh_timestamp": REFRESH_TIMESTAMP,
        }

    actual_table = policy["table_name"]
    actual_col = policy["column_name"]
    min_group = int(policy.get("minimum_group_size") or 0)

    if actual_table in _TABLES_WITH_STUDY_ID:
        rows = query_db(
            f"SELECT {actual_col} AS value, COUNT(*) AS count "
            f"FROM {actual_table} WHERE study_id = ? "
            f"GROUP BY {actual_col} ORDER BY count DESC",
            (STUDY_ID,),
        )
    else:
        rows = query_db(
            f"SELECT {actual_col} AS value, COUNT(*) AS count "
            f"FROM {actual_table} "
            f"GROUP BY {actual_col} ORDER BY count DESC"
        )

    suppressed = 0
    clean: List[Dict] = []
    for row in rows:
        if min_group > 0 and row["count"] < min_group:
            suppressed += 1
        else:
            clean.append(row)

    return {
        "field_id": field_id,
        "table": actual_table,
        "column": actual_col,
        "business_name": policy["business_name"],
        "exposure_status": policy["exposure_status"],
        "allowed_operations": policy["allowed_operations"],
        "valid_values_note": policy["valid_values_note"],
        "value_distribution": clean,
        "total_distinct_values": len(rows),
        "suppressed_groups": suppressed,
        "minimum_group_size_applied": min_group,
        "filters_applied": {"study_id": STUDY_ID} if actual_table in _TABLES_WITH_STUDY_ID else {},
        "source_table": actual_table,
        "refresh_timestamp": REFRESH_TIMESTAMP,
    }


# ── KPI Status Explanation ───────────────────────────────────────────────────

def get_kpi_status_explanation(kpi_name: str) -> Dict[str, Any]:
    """
    Returns current KPI value, RAG status, governing threshold, and KPI definition
    in one integrated response. Use when asked WHY a KPI is Red/Yellow/Green.
    More efficient than calling a named KPI tool + get_kpi_definition() separately.
    """
    kpi_lower = kpi_name.strip().lower()

    # Map user-supplied names to canonical name + data fetch function
    _MAP: Dict[str, tuple] = {
        "enrollment gap":          ("Enrollment Gap",          get_enrollment_gap),
        "open query count":        ("Open Query Count",        get_open_query_count),
        "open queries":            ("Open Query Count",        get_open_query_count),
        "median query age":        ("Median Query Age",        get_median_query_age),
        "screen failure rate":     ("Screen Failure Rate",     get_screen_failure_rate),
        "activation delay":        ("Activation Delay",        get_activation_delay),
        "late visit rate":         ("Late Visit Rate",         get_late_visit_rate),
        "protocol deviation count":("Protocol Deviation Count",get_deviation_count),
        "protocol deviations":     ("Protocol Deviation Count",get_deviation_count),
        "data freshness":          ("Data Freshness",          get_dataset_metadata),
    }

    match = _MAP.get(kpi_lower)
    if not match:
        for key, val in _MAP.items():
            if key in kpi_lower or kpi_lower in key:
                match = val
                break

    if not match:
        return {
            "error": True,
            "message": f"'{kpi_name}' is not a recognised dashboard KPI.",
            "available_kpis": [
                "Enrollment Gap", "Open Query Count", "Median Query Age",
                "Screen Failure Rate", "Activation Delay", "Late Visit Rate",
                "Protocol Deviation Count", "Data Freshness",
            ],
            "refresh_timestamp": REFRESH_TIMESTAMP,
        }

    canonical, fn = match
    kpi_def = _kpi_def(canonical)
    current = fn()

    # Extract the headline value and compute RAG
    value: Any = None
    rag: str = "Green"

    if canonical == "Enrollment Gap":
        gaps = [r["enrollment_gap_cumulative"] for r in current.get("data", [])]
        value = min(gaps) if gaps else None
        rag = "Red" if value is not None and value <= -8 else (
              "Yellow" if value is not None and value <= -3 else "Green")

    elif canonical == "Open Query Count":
        value = current.get("total_open")
        rag = "Red" if value is not None and value > 80 else (
              "Yellow" if value is not None and value > 40 else "Green")

    elif canonical == "Median Query Age":
        value = current.get("overall_median_days")
        rag = "Red" if value is not None and value > 30 else (
              "Yellow" if value is not None and value > 15 else "Green")

    elif canonical == "Screen Failure Rate":
        value = current.get("overall_rate_pct")
        rag = "Red" if value is not None and value > 18 else (
              "Yellow" if value is not None and value >= 12 else "Green")

    elif canonical == "Activation Delay":
        value = current.get("sites_red_21_plus")
        rag = "Red" if value is not None and value >= 4 else (
              "Yellow" if value is not None and value > 0 else "Green")

    elif canonical == "Late Visit Rate":
        value = current.get("overall_late_rate_pct")
        rag = "Red" if value is not None and value > 15 else (
              "Yellow" if value is not None and value >= 8 else "Green")

    elif canonical == "Protocol Deviation Count":
        value = current.get("total_deviations")
        critical = current.get("total_critical", 0)
        rag = "Red" if critical > 0 else "Yellow"

    elif canonical == "Data Freshness":
        value = REFRESH_TIMESTAMP
        rag = "Green"

    return {
        "kpi": canonical,
        "current_value": value,
        "rag_status": rag,
        "kpi_definition": kpi_def,
        "threshold_rule": kpi_def.get("interpretation_rule", "") if kpi_def else "",
        "calculation_logic": kpi_def.get("calculation_logic", "") if kpi_def else "",
        "source_tables": current.get("source_tables", []),
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"study_id": STUDY_ID},
        "governance_note": (
            f"RAG '{rag}' is governed by the threshold in kpi_definitions. "
            f"Current headline value: {value}."
        ),
    }


# ── ISO-3 country code map (for world map choropleth) ────────────────────────

_ISO3 = {
    "United States": "USA", "Canada": "CAN", "Germany": "DEU",
    "France": "FRA", "Spain": "ESP", "Italy": "ITA",
    "Netherlands": "NLD", "United Kingdom": "GBR", "Poland": "POL",
    "Belgium": "BEL", "Brazil": "BRA", "Argentina": "ARG",
}


def get_country_map_data() -> Dict[str, Any]:
    """Country-level RAG and site count for geographic choropleth map."""
    rows = query_db("""
        SELECT ep.country, ep.region,
               ep.country_risk_status          AS rag,
               ep.enrollment_gap_cumulative    AS enrollment_gap,
               ep.planned_cumulative_enrollment AS planned,
               ep.actual_cumulative_enrollment  AS actual,
               COUNT(s.site_id)                                                  AS site_count,
               SUM(CASE WHEN s.site_risk_status = 'Red'    THEN 1 ELSE 0 END)   AS red_sites,
               SUM(CASE WHEN s.site_risk_status = 'Yellow' THEN 1 ELSE 0 END)   AS yellow_sites,
               SUM(CASE WHEN s.site_risk_status = 'Green'  THEN 1 ELSE 0 END)   AS green_sites
        FROM enrollment_plan ep
        LEFT JOIN sites s ON ep.country = s.country AND s.study_id = ep.study_id
        WHERE ep.study_id = ?
          AND ep.month_start = (SELECT MAX(month_start) FROM enrollment_plan WHERE study_id = ?)
        GROUP BY ep.country, ep.region, ep.country_risk_status,
                 ep.enrollment_gap_cumulative, ep.planned_cumulative_enrollment,
                 ep.actual_cumulative_enrollment
        ORDER BY ep.enrollment_gap_cumulative ASC
    """, (STUDY_ID, STUDY_ID))

    for row in rows:
        row["iso3"] = _ISO3.get(row["country"], "")

    return {
        "countries": rows,
        "source_tables": ["enrollment_plan", "sites"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"study_id": STUDY_ID, "month": "latest"},
    }


def get_subject_pipeline() -> Dict[str, Any]:
    """Subject funnel counts, screen failure reasons, and treatment arm balance."""
    total      = query_db("SELECT COUNT(*) AS c FROM subjects WHERE study_id = ?", (STUDY_ID,))[0]["c"]
    failed     = query_db("SELECT COUNT(*) AS c FROM subjects WHERE study_id = ? AND screen_failed_flag = 1", (STUDY_ID,))[0]["c"]
    enrolled   = total - failed
    randomized = query_db("""
        SELECT COUNT(*) AS c FROM subjects
        WHERE study_id = ? AND screen_failed_flag = 0
          AND randomized_date IS NOT NULL AND randomized_date != ''
    """, (STUDY_ID,))[0]["c"]
    on_treatment = query_db(
        "SELECT COUNT(*) AS c FROM subjects WHERE study_id = ? AND subject_status = 'On Treatment'",
        (STUDY_ID,))[0]["c"]
    follow_up = query_db(
        "SELECT COUNT(*) AS c FROM subjects WHERE study_id = ? AND subject_status = 'Follow-up'",
        (STUDY_ID,))[0]["c"]
    discontinued = query_db(
        "SELECT COUNT(*) AS c FROM subjects WHERE study_id = ? AND subject_status = 'Discontinued'",
        (STUDY_ID,))[0]["c"]

    sf_reasons = query_db("""
        SELECT screen_failure_reason AS reason, COUNT(*) AS count
        FROM subjects
        WHERE study_id = ? AND screen_failed_flag = 1
          AND screen_failure_reason IS NOT NULL AND screen_failure_reason != ''
        GROUP BY screen_failure_reason ORDER BY count DESC
    """, (STUDY_ID,))

    arms = query_db("""
        SELECT arm, COUNT(*) AS count
        FROM subjects
        WHERE study_id = ? AND screen_failed_flag = 0 AND arm IS NOT NULL AND arm != ''
        GROUP BY arm ORDER BY count DESC
    """, (STUDY_ID,))

    age_bands = query_db("""
        SELECT age_band, COUNT(*) AS count
        FROM subjects
        WHERE study_id = ? AND screen_failed_flag = 0
          AND age_band IS NOT NULL AND age_band != ''
        GROUP BY age_band ORDER BY count DESC
    """, (STUDY_ID,))

    return {
        "funnel": [
            {"stage": "Screened",      "count": total,        "type": "total"},
            {"stage": "Screen Failed", "count": failed,       "type": "loss"},
            {"stage": "Enrolled",      "count": enrolled,     "type": "active"},
            {"stage": "Randomized",    "count": randomized,   "type": "active"},
            {"stage": "On Treatment",  "count": on_treatment, "type": "active"},
            {"stage": "Follow-up",     "count": follow_up,    "type": "followup"},
            {"stage": "Discontinued",  "count": discontinued, "type": "loss"},
        ],
        "screen_failure_reasons": sf_reasons,
        "arms": arms,
        "age_bands": age_bands,
        "total_screened": total,
        "source_tables": ["subjects"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"study_id": STUDY_ID},
    }


def get_deviation_categories() -> Dict[str, Any]:
    """Deviations broken down by category × severity, plus open-deviation aging buckets."""
    by_category = query_db("""
        SELECT deviation_category AS category,
               SUM(CASE WHEN severity = 'Critical' THEN 1 ELSE 0 END) AS critical,
               SUM(CASE WHEN severity = 'Major'    THEN 1 ELSE 0 END) AS major,
               SUM(CASE WHEN severity = 'Minor'    THEN 1 ELSE 0 END) AS minor,
               COUNT(*) AS total
        FROM deviations
        WHERE study_id = ?
        GROUP BY deviation_category
        ORDER BY critical DESC, major DESC, total DESC
    """, (STUDY_ID,))

    open_aging = query_db("""
        SELECT
            CASE
                WHEN age_days <= 30 THEN '0–30d'
                WHEN age_days <= 60 THEN '31–60d'
                WHEN age_days <= 90 THEN '61–90d'
                ELSE '90+d'
            END AS bucket,
            severity, COUNT(*) AS count
        FROM deviations
        WHERE study_id = ? AND deviation_status != 'Closed'
        GROUP BY bucket, severity ORDER BY bucket, severity
    """, (STUDY_ID,))

    summary = query_db("""
        SELECT
            SUM(CASE WHEN severity = 'Critical' THEN 1 ELSE 0 END) AS total_critical,
            SUM(CASE WHEN severity = 'Major'    THEN 1 ELSE 0 END) AS total_major,
            SUM(CASE WHEN severity = 'Minor'    THEN 1 ELSE 0 END) AS total_minor,
            SUM(CASE WHEN deviation_status = 'Closed' THEN 1 ELSE 0 END) AS closed,
            COUNT(*) AS total
        FROM deviations WHERE study_id = ?
    """, (STUDY_ID,))

    return {
        "by_category": by_category,
        "open_aging": open_aging,
        "summary": summary[0] if summary else {},
        "source_tables": ["deviations"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"study_id": STUDY_ID},
    }


def get_enrollment_velocity() -> Dict[str, Any]:
    """Monthly enrollment increments (not cumulative) for pace/velocity analysis."""
    monthly = query_db("""
        SELECT month_start,
               SUM(COALESCE(actual_enrollment_month,  0)) AS monthly_actual,
               SUM(COALESCE(planned_enrollment_month, 0)) AS monthly_planned
        FROM enrollment_plan
        WHERE study_id = ?
        GROUP BY month_start ORDER BY month_start
    """, (STUDY_ID,))

    gap_row = query_db("""
        SELECT SUM(enrollment_gap_cumulative)    AS total_gap,
               SUM(planned_cumulative_enrollment) AS total_planned,
               SUM(actual_cumulative_enrollment)  AS total_actual
        FROM enrollment_plan
        WHERE study_id = ?
          AND month_start = (SELECT MAX(month_start) FROM enrollment_plan WHERE study_id = ?)
    """, (STUDY_ID, STUDY_ID))

    avg_planned = 0.0
    if monthly:
        avg_planned = round(sum(r["monthly_planned"] for r in monthly) / len(monthly), 1)

    return {
        "monthly": monthly,
        "avg_planned_rate": avg_planned,
        "latest_gap": gap_row[0] if gap_row else {},
        "source_tables": ["enrollment_plan"],
        "refresh_timestamp": REFRESH_TIMESTAMP,
        "filters_applied": {"study_id": STUDY_ID},
    }


# ── Governed Analysis (wrapper for query_engine) ──────────────────────────────

# Metrics that have dedicated named tools for the aggregate (no-dimension) case.
# run_governed_analysis is only needed for these when a dimensional breakdown is requested.
_NAMED_TOOL_ALTERNATIVES: Dict[str, str] = {
    "milestone_delay":            "get_milestone_status",
    "regulatory_approval_status": "get_regulatory_approval_status",
    "participant_milestone_dates":"get_participant_milestones",
    "site_startup_duration":      "get_site_startup_timeline",
    "protocol_amendment_count":   "get_protocol_versions",
}


def run_governed_analysis(
    analysis_type: str,
    metric: str,
    filters: Dict[str, Any],
    reasoning: str,
    dimension: Optional[str] = None,
    kpi_column: Optional[str] = None,
    compare_values: Optional[List] = None,
    limit: int = 20,
    order: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Thin wrapper that forwards a structured AI request to the query engine.
    The engine validates, compiles SQL from approved templates, and returns
    an evidence package. The AI never writes SQL.
    """
    # Routing enforcement: metrics with named tools should use those tools for
    # aggregate results. run_governed_analysis is only needed when a dimensional
    # breakdown is explicitly requested.
    named_alt = _NAMED_TOOL_ALTERNATIVES.get(metric)
    if named_alt and not dimension:
        return {
            "error": True,
            "error_code": "USE_NAMED_TOOL",
            "error_message": (
                f"Metric '{metric}' without a dimension should use the dedicated "
                f"tool '{named_alt}()' which returns a pre-formatted governed response. "
                "Call run_governed_analysis for this metric only when you need a "
                "specific dimensional breakdown not available in the named tool."
            ),
            "governance_note": (
                "Routing enforcement: named tools provide standard governed response formats "
                "for aggregate metrics. run_governed_analysis is for dimensional breakdowns only."
            ),
        }

    from .query_engine import validate_and_run
    request: Dict[str, Any] = {
        "analysis_type": analysis_type,
        "metric": metric,
        "filters": filters,
        "reasoning": reasoning,
    }
    if dimension is not None:
        request["dimension"] = dimension
    if kpi_column is not None:
        request["kpi_column"] = kpi_column
    if compare_values is not None:
        request["compare_values"] = compare_values
    if limit is not None:
        request["limit"] = limit
    if order is not None:
        request["order"] = order
    return validate_and_run(request)
