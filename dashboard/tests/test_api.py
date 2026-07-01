import time

from fastapi.testclient import TestClient

from app import audit, main


def test_kpi_summary_endpoint_returns_eight_cards():
    with TestClient(main.app) as client:
        response = client.get("/api/kpis/summary")

    assert response.status_code == 200
    payload = response.json()
    assert payload["study_id"] == "MOCK-TROPION-B01"
    assert len(payload["cards"]) == 8
    assert {card["kpi"] for card in payload["cards"]} >= {
        "Enrollment Gap",
        "Open Queries",
        "Data Freshness",
    }


def test_enrollment_trend_endpoint_shape():
    with TestClient(main.app) as client:
        response = client.get("/api/enrollment/trend")

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["months"]) > 0
    assert len(payload["totals"]["planned"]) == len(payload["months"])
    assert len(payload["totals"]["actual"]) == len(payload["months"])
    assert "Germany" in payload["by_country"]


def test_executive_summary_endpoint_shape():
    with TestClient(main.app) as client:
        response = client.get("/api/executive-summary")

    assert response.status_code == 200
    payload = response.json()
    assert payload["headline_cards"]
    assert payload["validation"]["valid"] is True
    assert payload["highest_risk_sites"]


def test_expanded_dashboard_endpoints_return_expected_payloads():
    endpoints = {
        "/api/milestones": "delayed",
        "/api/regulatory": "countries",
        "/api/startup": "averages_by_country",
        "/api/protocol": "data",
        "/api/portfolio": "data",
        "/api/validation": "valid",
    }

    with TestClient(main.app) as client:
        for path, key in endpoints.items():
            response = client.get(path)
            assert response.status_code == 200, path
            assert key in response.json(), path


def test_sites_endpoint_supports_country_filter():
    with TestClient(main.app) as client:
        response = client.get("/api/sites", params={"country": "Germany"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["country_filter"] == "Germany"
    assert payload["data"]
    assert all(row["country"] == "Germany" for row in payload["data"])


def test_provider_info_endpoint_reflects_env(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "openai")
    monkeypatch.setenv("AI_MODEL", "gpt-4o-mini")

    with TestClient(main.app) as client:
        response = client.get("/api/provider")

    assert response.status_code == 200
    payload = response.json()
    assert payload["active"]["provider"] == "openai"
    assert payload["active"]["model"] == "gpt-4o-mini"
    assert "anthropic" in payload["available"]


def test_root_serves_index_html():
    with TestClient(main.app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Clinical Trial Analytics" in response.text


def test_chat_requires_api_key(monkeypatch):
    for env_name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "KIMI_API_KEY"):
        monkeypatch.delenv(env_name, raising=False)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/chat",
            json={"messages": [{"role": "user", "content": "status?"}]},
        )

    assert response.status_code == 400
    assert "No API key found" in response.json()["detail"]


def test_chat_success_logs_audit(monkeypatch, tmp_path):
    audit_path = tmp_path / "audit.jsonl"
    monkeypatch.setattr(audit, "AUDIT_LOG_PATH", audit_path)

    def fake_chat(messages, api_key=None, provider_name=None, model=None, dashboard_context=None):
        assert messages[-1]["content"] == "What is the status?"
        assert api_key == "test-key"
        return {
            "response": "Status is green.",
            "tool_calls": [{"tool": "get_site_risk_summary", "input": {"country": "Germany"}}],
            "evidence": [{"tool": "get_site_risk_summary", "source_tables": ["sites"], "filters_applied": {}, "refresh_timestamp": "2026-06-01 09:00 Europe/Berlin"}],
            "governance_flags": [],
            "provider": "anthropic",
            "model": "claude-sonnet-4-6",
            "protocol": "tool_use",
            "stop_reason": "stop",
            "analysis_ids": ["ANL-123"],
        }

    monkeypatch.setattr(main, "ai_chat", fake_chat)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/chat",
            json={
                "messages": [{"role": "user", "content": "What is the status?"}],
                "api_key": "test-key",
                "session_id": "sess-api-success",
            },
        )

        export_response = client.get(
            "/api/chat/session-export",
            params={"session_id": "sess-api-success"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["response"] == "Status is green."
    assert payload["tool_calls"][0]["tool"] == "get_site_risk_summary"

    assert export_response.status_code == 200
    export_payload = export_response.json()
    assert export_payload["total"] == 1
    assert export_payload["turns"][0]["analysis_ids"] == ["ANL-123"]


def test_chat_returns_422_when_governed_chat_fails(monkeypatch):
    monkeypatch.setattr(
        main,
        "ai_chat",
        lambda *args, **kwargs: {"error": "provider failure", "response": None, "tool_calls": []},
    )

    with TestClient(main.app) as client:
        response = client.post(
            "/api/chat",
            json={
                "messages": [{"role": "user", "content": "What is the status?"}],
                "api_key": "test-key",
            },
        )

    assert response.status_code == 422
    assert response.json()["detail"] == "provider failure"


def test_chat_times_out(monkeypatch):
    monkeypatch.setattr(main, "CHAT_TIMEOUT_SECONDS", 0.001)

    def slow_chat(*args, **kwargs):
        time.sleep(0.05)
        return {"response": "late", "tool_calls": []}

    monkeypatch.setattr(main, "ai_chat", slow_chat)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/chat",
            json={
                "messages": [{"role": "user", "content": "What is the status?"}],
                "api_key": "test-key",
            },
        )

    assert response.status_code == 504
    assert "timed out" in response.json()["detail"]


def test_session_export_returns_logged_turns(monkeypatch, tmp_path):
    audit_path = tmp_path / "audit.jsonl"
    monkeypatch.setattr(audit, "AUDIT_LOG_PATH", audit_path)

    audit.log_turn(
        session_id="sess-export",
        question="What changed?",
        tool_calls=[{"tool": "run_governed_analysis", "input": {"metric": "screen_failure_count"}}],
        provider="anthropic",
        model="claude-sonnet-4-6",
        stop_reason="stop",
        analysis_ids=["ANL-999"],
    )

    with TestClient(main.app) as client:
        response = client.get("/api/chat/session-export", params={"session_id": "sess-export"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["turns"][0]["session_id"] == "sess-export"
    assert payload["turns"][0]["tools_called"][0]["tool"] == "run_governed_analysis"
