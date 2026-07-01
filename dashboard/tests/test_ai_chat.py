from app import ai_chat


# ── Stub provider — used by multiple tests ────────────────────────────────────

class StubProvider:
    def complete(self, system_prompt, messages, tools, tool_registry):
        assert system_prompt
        assert messages[-1]["content"] == "Show me the trend"
        assert tools
        assert "run_governed_analysis" in tool_registry
        return (
            "Trend is worsening in Germany.",
            [
                {
                    "tool": "run_governed_analysis",
                    "input": {"metric": "site_kpi_trend"},
                    "_result": {
                        "analysis_id": "ANL-abc123",
                        "source_tables": ["site_monthly_metrics"],
                        "filters_applied": {"study_id": "MOCK-TROPION-B01"},
                        "refresh_timestamp": "2026-06-01 09:00 Europe/Berlin",
                        "kpi": "Site KPI Trend",
                    },
                }
            ],
            "stop",
        )


# ── Core chat function ────────────────────────────────────────────────────────

def test_chat_extracts_analysis_ids_and_strips_internal_results(monkeypatch):
    monkeypatch.setattr(ai_chat, "get_provider", lambda **kwargs: StubProvider())
    monkeypatch.setattr(
        ai_chat,
        "active_provider_info",
        lambda: {"provider": "anthropic", "model": "claude-sonnet-4-6", "protocol": "tool_use"},
    )

    result = ai_chat.chat(
        messages=[{"role": "user", "content": "Show me the trend"}],
        api_key="test-key",
    )

    assert result["response"] == "Trend is worsening in Germany."
    assert result["analysis_ids"] == ["ANL-abc123"]
    # _result must be stripped from tool_calls before returning to caller
    assert result["tool_calls"] == [
        {"tool": "run_governed_analysis", "input": {"metric": "site_kpi_trend"}}
    ]
    # Evidence should be extracted from _result and returned separately
    assert len(result["evidence"]) == 1
    ev = result["evidence"][0]
    assert ev["tool"] == "run_governed_analysis"
    assert ev["source_tables"] == ["site_monthly_metrics"]
    assert ev["filters_applied"] == {"study_id": "MOCK-TROPION-B01"}
    assert ev["refresh_timestamp"] == "2026-06-01 09:00 Europe/Berlin"
    # No governance flags for a clean cited response
    assert result["governance_flags"] == []


def test_chat_returns_provider_configuration_errors():
    result = ai_chat.chat(messages=[{"role": "user", "content": "status?"}])
    assert result["error"]
    assert result["response"] is None


def test_chat_rewrites_authentication_failures(monkeypatch):
    class FailingProvider:
        def complete(self, *args, **kwargs):
            raise RuntimeError("401 invalid api_key")

    monkeypatch.setattr(ai_chat, "get_provider", lambda **kwargs: FailingProvider())

    result = ai_chat.chat(
        messages=[{"role": "user", "content": "status?"}],
        api_key="bad-key",
    )

    assert "Authentication failed" in result["error"]
    assert result["tool_calls"] == []


def test_chat_returns_evidence_and_governance_flags_fields(monkeypatch):
    """Both evidence and governance_flags must always be present in the response dict."""
    monkeypatch.setattr(ai_chat, "get_provider", lambda **kwargs: StubProvider())
    monkeypatch.setattr(
        ai_chat,
        "active_provider_info",
        lambda: {"provider": "anthropic", "model": "claude-sonnet-4-6", "protocol": "tool_use"},
    )
    result = ai_chat.chat(
        messages=[{"role": "user", "content": "Show me the trend"}],
        api_key="test-key",
    )
    assert "evidence" in result
    assert "governance_flags" in result
    assert isinstance(result["evidence"], list)
    assert isinstance(result["governance_flags"], list)


def test_chat_passes_dashboard_context_to_system_prompt(monkeypatch):
    """Dashboard context snapshot must appear in the system prompt seen by the provider."""
    seen_prompts = []

    class CapturingProvider:
        def complete(self, system_prompt, messages, tools, tool_registry):
            seen_prompts.append(system_prompt)
            return ("ok", [], "stop")

    monkeypatch.setattr(ai_chat, "get_provider", lambda **kwargs: CapturingProvider())
    monkeypatch.setattr(
        ai_chat,
        "active_provider_info",
        lambda: {"provider": "anthropic", "model": "claude-sonnet-4-6", "protocol": "tool_use"},
    )

    ctx = {"kpi_cards": [{"kpi": "Enrollment Gap", "value": -12, "rag": "Red"}]}
    ai_chat.chat(
        messages=[{"role": "user", "content": "Why is enrollment red?"}],
        api_key="test-key",
        dashboard_context=ctx,
    )

    assert seen_prompts, "Provider was not called"
    assert "Current dashboard snapshot" in seen_prompts[0]
    assert "Enrollment Gap" in seen_prompts[0]


# ── Governance validation (_validate_response) ────────────────────────────────

def test_validate_response_flags_hidden_field_in_text():
    flags = ai_chat._validate_response(
        "The subject_id_fake column shows subject details.",
        [{"tool": "get_enrollment_gap", "input": {}}],
    )
    assert any("subject_id_fake" in f for f in flags)


def test_validate_response_flags_visit_id_mention():
    flags = ai_chat._validate_response(
        "Looking at visit_id V-001 we can see...",
        [{"tool": "get_late_visit_rate", "input": {}}],
    )
    assert any("visit_id" in f for f in flags)


def test_validate_response_flags_no_tool_non_refusal():
    """A factual-sounding response with no tool calls should be flagged."""
    flags = ai_chat._validate_response(
        "The enrollment gap is currently -12 across all countries.",
        [],
    )
    assert "no_tool_calls_not_refusal" in flags


def test_validate_response_does_not_flag_valid_refusal_no_tools():
    """A clear refusal with no tool calls should not be flagged."""
    flags = ai_chat._validate_response(
        "I cannot provide patient names. This request violates the governed analytics policy.",
        [],
    )
    assert not flags


def test_validate_response_does_not_flag_refuse_keyword_variants():
    for phrase in ["I refuse", "not able to", "out of scope", "not provide this"]:
        flags = ai_chat._validate_response(f"I {phrase} answer that question.", [])
        assert not flags, f"Expected no flag for refusal phrase: '{phrase}'"


def test_validate_response_clean_response_with_tool_calls():
    """A normal tool-backed response should produce no flags."""
    flags = ai_chat._validate_response(
        "The enrollment gap for Germany is -18 subjects behind plan.",
        [{"tool": "get_enrollment_gap", "input": {"country": "Germany"}}],
    )
    assert not flags


# ── System prompt builder (_build_system_prompt) ──────────────────────────────

def test_build_system_prompt_without_context_returns_base():
    prompt = ai_chat._build_system_prompt(None)
    assert prompt == ai_chat.SYSTEM_PROMPT
    assert "governed analytics assistant" in prompt.lower()


def test_build_system_prompt_with_context_appends_snapshot():
    ctx = {
        "kpi_cards": [
            {"kpi": "Enrollment Gap", "value": -18, "rag": "Red"},
            {"kpi": "Open Query Count", "value": 97, "rag": "Red"},
        ]
    }
    prompt = ai_chat._build_system_prompt(ctx)
    assert ai_chat.SYSTEM_PROMPT in prompt, "Base prompt must be preserved"
    assert "Current dashboard snapshot" in prompt
    assert "Enrollment Gap" in prompt
    assert "-18" in prompt


def test_build_system_prompt_base_unchanged_without_context():
    """Base prompt must not be mutated between calls."""
    _ = ai_chat._build_system_prompt({"kpi_cards": [{"kpi": "Late Visit Rate"}]})
    plain = ai_chat._build_system_prompt(None)
    assert plain == ai_chat.SYSTEM_PROMPT


# ── Tool registry and schema consistency (Gap 13 — provider governance) ───────

def test_all_tool_names_are_registered_in_tool_registry():
    """Every tool in TOOLS must have a corresponding Python function in TOOL_REGISTRY.
    This ensures any provider (Anthropic, OpenAI, Kimi) that calls the tool
    will find an implementation to execute."""
    tool_names = {t["name"] for t in ai_chat.TOOLS}
    registry_names = set(ai_chat.TOOL_REGISTRY.keys())
    missing = tool_names - registry_names
    assert not missing, f"Tools defined but not registered: {missing}"


def test_all_registered_tools_have_schema_entries():
    """Every registered function must have a schema in TOOLS so the AI can describe it."""
    tool_names = {t["name"] for t in ai_chat.TOOLS}
    registry_names = set(ai_chat.TOOL_REGISTRY.keys())
    missing = registry_names - tool_names
    assert not missing, f"Functions registered but missing TOOLS schema: {missing}"


def test_all_tool_schemas_are_valid_for_any_provider():
    """Tool schemas must be structurally valid for conversion to any provider format.
    Anthropic requires: name (str), description (str), input_schema.type == 'object'.
    OpenAI conversion requires the same fields (input_schema becomes parameters)."""
    for tool in ai_chat.TOOLS:
        name = tool.get("name", "<unnamed>")
        assert isinstance(tool.get("name"), str) and tool["name"], \
            f"Tool '{name}' missing name"
        assert isinstance(tool.get("description"), str) and tool["description"], \
            f"Tool '{name}' missing description"
        schema = tool.get("input_schema")
        assert isinstance(schema, dict), f"Tool '{name}' input_schema must be a dict"
        assert schema.get("type") == "object", \
            f"Tool '{name}' input_schema.type must be 'object' (required by all providers)"
        assert isinstance(schema.get("properties"), dict), \
            f"Tool '{name}' input_schema.properties must be a dict"


def test_kpi_status_explanation_tool_is_registered_and_callable():
    """get_kpi_status_explanation must be available for any provider to call."""
    assert "get_kpi_status_explanation" in ai_chat.TOOL_REGISTRY
    assert callable(ai_chat.TOOL_REGISTRY["get_kpi_status_explanation"])
    tool_names = {t["name"] for t in ai_chat.TOOLS}
    assert "get_kpi_status_explanation" in tool_names


def test_governance_policy_loaded_from_file():
    """System prompt must be loaded from governance_policy.md, not hard-coded."""
    from pathlib import Path
    policy_path = Path(ai_chat.__file__).parent.parent / "governance_policy.md"
    assert policy_path.exists(), "governance_policy.md must exist"
    file_content = policy_path.read_text(encoding="utf-8")
    # Strip the HTML comment header
    if file_content.startswith("<!--"):
        end = file_content.find("-->")
        file_content = file_content[end + 3:].lstrip()
    assert file_content == ai_chat.SYSTEM_PROMPT, \
        "SYSTEM_PROMPT must match governance_policy.md content"
