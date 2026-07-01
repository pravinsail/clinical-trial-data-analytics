from app import queries


def test_governed_data_catalog_excludes_hidden_fields_and_exposes_metric_catalog():
    result = queries.get_governed_data_catalog()

    assert result["hidden_fields_excluded"] is True
    assert result["total_visible_fields"] > 0
    assert result["metric_catalog"]

    visible_subject_columns = {entry["column"] for entry in result["field_catalog"]["subjects"]}
    assert "subject_id_fake" not in visible_subject_columns


def test_field_profile_rejects_hidden_fields():
    result = queries.get_field_profile("subject_id_fake")

    assert result["error"] is True
    assert "not accessible" in result["message"]


def test_field_profile_returns_distribution_for_allowed_categorical_field():
    result = queries.get_field_profile("subjects.subject_status")

    assert result["field_id"] == "subjects.subject_status"
    assert result["source_table"] == "subjects"
    assert result["minimum_group_size_applied"] == 5
    assert result["value_distribution"]


def test_milestone_and_regulatory_helpers_return_rows():
    milestone = queries.get_milestone_status()
    regulatory = queries.get_regulatory_approval_status()
    participant = queries.get_participant_milestones()

    assert milestone["total_milestones"] == len(milestone["data"]) > 0
    assert regulatory["total_milestones"] == len(regulatory["data"]) > 0
    assert participant["data"]


def test_site_startup_protocol_portfolio_and_screening_helpers_return_expected_shapes():
    startup = queries.get_site_startup_timeline()
    protocol = queries.get_protocol_versions()
    portfolio = queries.get_study_portfolio()
    screening = queries.get_screening_metrics()

    assert startup["overall_avg_days"] is not None
    assert startup["data"]
    assert protocol["amendment_count"] >= 0
    assert protocol["current_version"]
    assert portfolio["data"]["study_id"] == queries.STUDY_ID
    assert screening["data"]


def test_run_governed_analysis_wrapper_returns_evidence_package():
    result = queries.run_governed_analysis(
        analysis_type="breakdown",
        metric="screen_failure_count",
        dimension="country",
        filters={"study_id": queries.STUDY_ID},
        reasoning="Validate wrapper path",
    )

    assert not result.get("error")
    assert result["metric"] == "screen_failure_count"
    assert result["analysis_id"].startswith("ANL-")
