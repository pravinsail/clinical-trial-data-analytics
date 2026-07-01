from app.database import get_connection, get_validation_report
from app.validation import validate_workspace_assets


def test_workspace_validation_report_is_healthy():
    report = get_validation_report()

    assert report["valid"] is True
    assert report["checked_tables"] == 21
    assert report["checked_views"] == 4
    assert report["checked_metrics"] == 19
    assert report["errors"] == []


def test_workspace_validation_function_accepts_current_schema():
    conn = get_connection()
    table_names = [
        "studies", "sites", "subjects", "visits", "queries", "enrollment_plan",
        "deviations", "kpi_definitions", "site_monthly_metrics", "source_reference",
        "ai_tool_test_cases", "data_dictionary", "column_policy", "site_master_extended",
        "trial_milestones", "regulatory_milestones", "participant_milestones",
        "protocol_versions", "study_portfolio", "study_team_assignments", "tmf_milestones",
    ]
    loaded_schemas = {
        name: [row[1] for row in conn.execute(f"PRAGMA table_info({name})").fetchall()]
        for name in table_names
    }

    report = validate_workspace_assets(conn, loaded_schemas, missing_files=[])

    assert report["valid"] is True
    assert report["errors"] == []
