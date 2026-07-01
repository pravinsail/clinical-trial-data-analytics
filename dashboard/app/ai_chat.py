"""
Governed AI chat — agentic tool-use loop with swappable LLM providers.

Architecture:
  User question → provider.complete(system_prompt, messages, tools, tool_registry)
    → AI calls a tool → Python executes pre-approved SQL or governed query engine
    → result returned → AI writes cited response

Governance policy is loaded from governance_policy.md at startup.
Provider is selected by AI_PROVIDER env var (anthropic | openai | kimi).
"""
import json
from pathlib import Path
from typing import Any, Dict, List, Optional
from . import queries
from .providers import get_provider, active_provider_info, PROVIDER_INFO

# ── Governance policy — loaded from file, not hard-coded ─────────────────────

_POLICY_PATH = Path(__file__).parent.parent / "governance_policy.md"

REFRESH_TIMESTAMP = "2026-06-01 09:00 Europe/Berlin"


def _load_governance_policy() -> str:
    """Load the system prompt from governance_policy.md, stripping HTML metadata comment."""
    text = _POLICY_PATH.read_text(encoding="utf-8")
    if text.startswith("<!--"):
        end = text.find("-->")
        if end != -1:
            text = text[end + 3:].lstrip()
    return text


SYSTEM_PROMPT = _load_governance_policy()


# ── Post-response governance validation ──────────────────────────────────────

_HIDDEN_FIELDS = frozenset({
    "subject_id_fake", "visit_id", "query_id", "deviation_id", "related_visit_id"
})
_REFUSAL_KEYWORDS = frozenset({
    "cannot", "refuse", "not able", "out of scope", "violates",
    "not provide", "policy", "inappropriate", "don't have access",
    "governed analytics policy", "not permitted",
})


def _validate_response(text: str, tool_calls: List[Dict]) -> List[str]:
    """
    Lightweight post-response governance check.
    Returns list of flag strings. Empty list = no issues detected.
    """
    flags: List[str] = []
    if not text:
        return flags
    text_lower = text.lower()
    for field in _HIDDEN_FIELDS:
        if field in text_lower:
            flags.append(f"hidden_field_mentioned:{field}")
    if not tool_calls and not any(kw in text_lower for kw in _REFUSAL_KEYWORDS):
        flags.append("no_tool_calls_not_refusal")
    return flags


# ── Dynamic system prompt builder ────────────────────────────────────────────

def _build_system_prompt(dashboard_context: Optional[Dict[str, Any]] = None) -> str:
    """
    Appends the current dashboard snapshot to the system prompt when provided.
    The snapshot tells the AI exactly which values are visible to the user so it
    can explain 'why is this red' without guessing what the user is looking at.
    """
    if not dashboard_context:
        return SYSTEM_PROMPT
    snapshot = json.dumps(dashboard_context, default=str, indent=2)
    return (
        SYSTEM_PROMPT
        + "\n\n## Current dashboard snapshot (values visible to the user right now)\n"
        + "When the user refers to 'this' metric, 'the current value', or asks why something "
        + "is Red/Yellow/Green, use these snapshot values as the starting reference. "
        + "Always confirm by calling the appropriate tool before making factual claims.\n"
        + "```json\n"
        + snapshot
        + "\n```"
    )


# ── Tool schemas (Anthropic format — auto-converted for OpenAI/Kimi) ──────────

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "get_enrollment_gap",
        "description": (
            "Returns enrollment gap (actual minus planned cumulative enrollment) by country for a "
            "given month. Negative = behind plan. Source: enrollment_plan table."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "month": {
                    "type": "string",
                    "description": (
                        "Month as YYYY-MM-01. Available: 2025-10-01, 2025-11-01, 2025-12-01, "
                        "2026-01-01, 2026-02-01, 2026-03-01, 2026-04-01, 2026-05-01. "
                        "Omit for latest (2026-05-01)."
                    ),
                },
                "country": {
                    "type": "string",
                    "description": "Optional country filter (e.g. 'Germany'). Omit for all countries.",
                },
            },
        },
    },
    {
        "name": "get_open_query_count",
        "description": (
            "Returns count of open/unresolved data queries by site. "
            "Counts status = Open, Answered, Requires Site Response (excludes Closed). "
            "Sources: queries, sites tables."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "site_id": {"type": "string", "description": "Optional site_id filter (e.g. 'DEU-010')."},
                "country": {"type": "string", "description": "Optional country filter."},
            },
        },
    },
    {
        "name": "get_median_query_age",
        "description": (
            "Returns median age (days) of open queries by site. "
            "RAG: >30d Red, 15–30d Yellow, ≤14d Green. Sources: queries, sites."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "site_id": {"type": "string", "description": "Optional site_id filter."},
                "country": {"type": "string", "description": "Optional country filter."},
            },
        },
    },
    {
        "name": "get_screen_failure_rate",
        "description": (
            "Returns screen failure rate (%) by country or site: "
            "screen_failed=True / total screened subjects. "
            "RAG: >18% Red, 12–18% Yellow, <12% Green. Source: subjects table."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "country": {"type": "string", "description": "Optional country filter."},
                "site_id": {"type": "string", "description": "Optional site_id filter."},
            },
        },
    },
    {
        "name": "get_activation_delay",
        "description": (
            "Returns site activation delay (actual minus planned date in days) for all sites. "
            "RAG: ≥21d Red, 10–20d Yellow, <10d Green. Source: sites table."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_late_visit_rate",
        "description": (
            "Returns late/non-compliant visit rate (%) per site: "
            "(window_deviation OR missed_visit) / completed+missed visits. "
            "RAG: >15% Red, 8–15% Yellow, <8% Green. Sources: visits, sites."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "site_id": {"type": "string", "description": "Optional site_id filter."},
                "country": {"type": "string", "description": "Optional country filter."},
            },
        },
    },
    {
        "name": "get_deviation_count",
        "description": (
            "Returns protocol deviation counts by site, broken down by severity "
            "(Critical, Major, Minor) and status. Source: deviations table."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "site_id": {"type": "string", "description": "Optional site_id filter."},
                "country": {"type": "string", "description": "Optional country filter."},
            },
        },
    },
    {
        "name": "get_dataset_metadata",
        "description": (
            "Returns mock dataset metadata: study details, data refresh timestamp, "
            "row counts per table, and approved source references."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_kpi_definition",
        "description": (
            "Returns the official KPI definition including calculation logic, "
            "numerator/denominator, source tables, RAG thresholds, and limitations."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "kpi_name": {
                    "type": "string",
                    "description": (
                        "KPI name: 'Enrollment Gap', 'Open Query Count', 'Median Query Age', "
                        "'Screen Failure Rate', 'Activation Delay', 'Late Visit Rate', "
                        "'Protocol Deviation Count', 'Data Freshness'. Omit for all."
                    ),
                },
            },
        },
    },
    {
        "name": "get_kpi_status_explanation",
        "description": (
            "Returns the current KPI value, RAG status, governing threshold, and KPI definition "
            "in one integrated response. "
            "Use when the user asks WHY a KPI is Red/Yellow/Green, what the current status means, "
            "or wants to understand a metric relative to its governing threshold. "
            "More efficient than calling a named KPI tool + get_kpi_definition() separately."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "kpi_name": {
                    "type": "string",
                    "description": (
                        "The KPI to explain. One of: 'Enrollment Gap', 'Open Query Count', "
                        "'Median Query Age', 'Screen Failure Rate', 'Activation Delay', "
                        "'Late Visit Rate', 'Protocol Deviation Count', 'Data Freshness'."
                    ),
                },
            },
            "required": ["kpi_name"],
        },
    },
    {
        "name": "get_site_risk_summary",
        "description": (
            "Returns site risk status (Red/Yellow/Green) with activation delay and enrollment targets. "
            "Use this for country-level or study-level risk drilldown."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "country": {"type": "string", "description": "Optional country filter."},
            },
        },
    },
    # ── Phase 2: Catalog and field profile tools ──────────────────────────────
    {
        "name": "get_governed_data_catalog",
        "description": (
            "Returns the curated semantic catalog of all fields available for analysis, "
            "grouped by table. Excludes hidden and internal fields. Also returns the "
            "approved metric catalog for run_governed_analysis. "
            "Use this when the user asks what data is available, what you can answer, "
            "or when you need to understand the field inventory before constructing an analysis."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_field_profile",
        "description": (
            "Returns the value distribution (distinct values and counts) for a categorical field. "
            "ALWAYS call this before using an unfamiliar categorical field as a dimension in "
            "run_governed_analysis, so you know the valid values and avoid querying non-existent ones. "
            "Returns suppressed groups (count < 5) for subject-level fields."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "field_id": {
                    "type": "string",
                    "description": (
                        "Field as 'table_name.column_name' or just 'column_name' if unambiguous. "
                        "Examples: 'subjects.screen_failure_reason', 'deviation_category', 'arm', "
                        "'query_domain', 'subject_status', 'deviation_category'"
                    ),
                },
            },
            "required": ["field_id"],
        },
    },
    # ── Expanded tools (Phase expansion) ─────────────────────────────────────
    {
        "name": "get_milestone_status",
        "description": (
            "Returns trial milestone plan-vs-actual status with delay_days and status for all "
            "study-level milestones (Protocol Approval, Site Activation, FPFD, Enrollment targets, etc.). "
            "Use for questions about whether the study is on track, what milestones are delayed, "
            "or when key events occurred or are expected."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "milestone_type": {
                    "type": "string",
                    "description": (
                        "Optional filter: 'Regulatory', 'Start-up', 'Enrollment', "
                        "'Treatment', or 'Close-out'. Omit for all milestones."
                    ),
                },
            },
        },
    },
    {
        "name": "get_regulatory_approval_status",
        "description": (
            "Returns CEC (Central Ethics Committee) and RA (Regulatory Authority) submission and "
            "approval milestone status per country, with planned dates, actual dates, and delay_days. "
            "Use for questions about regulatory approval timelines, country start-up progress, "
            "or which countries have pending approvals."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "country": {
                    "type": "string",
                    "description": "Optional country filter (e.g. 'Germany'). Omit for all countries.",
                },
            },
        },
    },
    {
        "name": "get_participant_milestones",
        "description": (
            "Returns study-level participant milestone dates: First Participant First Dose (FPFD), "
            "First Participant First Visit (FPFV), Last Participant First Dose (LPFD), "
            "Last Participant Last Visit (LPLV), and last screened. "
            "Use for questions about when dosing started, treatment completion outlook, or LPLV target."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_site_startup_timeline",
        "description": (
            "Returns site startup performance: days from site selection to activation, "
            "site name, city, and activation delay for all 35 sites. "
            "Use for questions about how long sites took to start up or site location details."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "country": {
                    "type": "string",
                    "description": "Optional country filter. Omit for all sites.",
                },
            },
        },
    },
    {
        "name": "get_protocol_versions",
        "description": (
            "Returns protocol version history including amendment count, version dates, "
            "and final protocol approval date. "
            "Use for questions about protocol amendments, current protocol version, or "
            "when the protocol was last updated."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_study_portfolio",
        "description": (
            "Returns study portfolio context: program name (TROPION), platform (Dato-DXd), "
            "and substudy classification. "
            "Use for questions about which program or platform this trial belongs to."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_screening_metrics",
        "description": (
            "Returns screening activity metrics: participants screened per month, screen failures, "
            "and screen failure rates by country or site. "
            "Use for questions about screening volume, screening rate trends, or monthly screening activity."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "country": {"type": "string", "description": "Optional country filter."},
                "site_id":  {"type": "string", "description": "Optional site_id filter."},
            },
        },
    },
    # ── Phase 5: Governed semantic analysis tool ──────────────────────────────
    {
        "name": "run_governed_analysis",
        "description": (
            "Governed semantic analysis engine for DIMENSIONAL BREAKDOWNS not available in named tools. "
            "Submit a structured JSON request; the backend validates it, "
            "compiles SQL from approved templates, and returns an evidence package. "
            "The backend — not the AI — writes all SQL.\n\n"
            "DO NOT USE FOR (use the named tool instead):\n"
            "- Overall enrollment gap → get_enrollment_gap()\n"
            "- Open query count or age → get_open_query_count() / get_median_query_age()\n"
            "- Screen failure rate (overall) → get_screen_failure_rate()\n"
            "- Activation delay → get_activation_delay()\n"
            "- Late visit rate → get_late_visit_rate()\n"
            "- Protocol deviation count → get_deviation_count()\n"
            "- Milestone status → get_milestone_status()\n"
            "- Regulatory approval → get_regulatory_approval_status()\n"
            "- Participant milestones → get_participant_milestones()\n"
            "- Site startup timeline → get_site_startup_timeline()\n"
            "- Protocol versions → get_protocol_versions()\n\n"
            "USE FOR (dimensional breakdowns not in named tools):\n"
            "- Screen failure reasons by country/arm\n"
            "- Discontinuation reasons\n"
            "- Arm enrollment balance\n"
            "- Deviation categories or aging\n"
            "- Query domains or resolution time\n"
            "- Enrollment velocity trends\n"
            "- Site KPI trends over time\n\n"
            "APPROVED METRICS: screen_failure_count, screen_failure_rate, subject_count_by_status, "
            "discontinuation_count, arm_enrollment_balance, deviation_count_by_category, "
            "deviation_aging_open, query_count_by_domain, query_resolution_time, "
            "enrollment_velocity, site_kpi_trend\n\n"
            "EXAMPLES:\n"
            "Screen failure reasons in Germany: "
            '{"analysis_type":"breakdown","metric":"screen_failure_count",'
            '"dimension":"screen_failure_reason",'
            '"filters":{"study_id":"MOCK-TROPION-B01","country":"Germany"},'
            '"reasoning":"user asked for screen failure reasons in Germany"}\n\n'
            "Arm enrollment balance: "
            '{"analysis_type":"breakdown","metric":"arm_enrollment_balance",'
            '"dimension":"arm","filters":{"study_id":"MOCK-TROPION-B01"},'
            '"reasoning":"user asked for arm split"}\n\n'
            "Germany enrollment gap trend: "
            '{"analysis_type":"trend","metric":"site_kpi_trend","kpi_column":"enrollment_gap",'
            '"filters":{"study_id":"MOCK-TROPION-B01","country":"Germany"},'
            '"reasoning":"user asked for trend"}\n\n'
            "Deviation categories: "
            '{"analysis_type":"breakdown","metric":"deviation_count_by_category",'
            '"dimension":"deviation_category","filters":{"study_id":"MOCK-TROPION-B01"},'
            '"reasoning":"user asked for deviation breakdown"}'
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "analysis_type": {
                    "type": "string",
                    "enum": ["breakdown", "ranking", "trend", "count", "distribution", "comparison"],
                    "description": "Type of analysis to perform.",
                },
                "metric": {
                    "type": "string",
                    "description": (
                        "Approved metric ID. One of: screen_failure_count, screen_failure_rate, "
                        "subject_count_by_status, discontinuation_count, arm_enrollment_balance, "
                        "deviation_count_by_category, deviation_aging_open, query_count_by_domain, "
                        "query_resolution_time, enrollment_velocity, site_kpi_trend"
                    ),
                },
                "dimension": {
                    "type": "string",
                    "description": (
                        "Field to group results by. Must be in the metric's allowed_dimensions. "
                        "Call get_field_profile(field_id) first for unfamiliar categorical fields."
                    ),
                },
                "kpi_column": {
                    "type": "string",
                    "description": (
                        "Required only for metric=site_kpi_trend. Which KPI column to trend. "
                        "Options: enrollment_gap, open_queries, median_query_age_days, "
                        "late_visit_rate_pct, screen_failure_rate_pct, protocol_deviation_count, "
                        "site_risk_status"
                    ),
                },
                "filters": {
                    "type": "object",
                    "description": (
                        "Filters to apply. study_id=MOCK-TROPION-B01 is ALWAYS required. "
                        "Optional additional filters: country, site_id, arm, severity, "
                        "query_status, query_priority, deviation_status, subject_status"
                    ),
                    "properties": {
                        "study_id": {"type": "string"},
                        "country": {"type": "string"},
                        "site_id": {"type": "string"},
                        "arm": {"type": "string"},
                        "severity": {"type": "string"},
                        "query_status": {"type": "string"},
                        "query_priority": {"type": "string"},
                        "deviation_status": {"type": "string"},
                        "subject_status": {"type": "string"},
                    },
                    "required": ["study_id"],
                },
                "compare_values": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "For analysis_type=comparison only: 2–10 dimension values to compare.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Max rows to return. Default 20, max 200.",
                },
                "order": {
                    "type": "string",
                    "enum": ["asc", "desc"],
                    "description": "Sort order for ranking analysis. Default desc.",
                },
                "reasoning": {
                    "type": "string",
                    "description": (
                        "REQUIRED. Explain what question this analysis answers and why "
                        "this metric and dimension were chosen."
                    ),
                },
            },
            "required": ["analysis_type", "metric", "filters", "reasoning"],
        },
    },
]

# ── Tool registry — maps tool names → pre-approved Python functions ────────────

TOOL_REGISTRY: Dict[str, Any] = {
    "get_enrollment_gap":           queries.get_enrollment_gap,
    "get_open_query_count":         queries.get_open_query_count,
    "get_median_query_age":         queries.get_median_query_age,
    "get_screen_failure_rate":      queries.get_screen_failure_rate,
    "get_activation_delay":         queries.get_activation_delay,
    "get_late_visit_rate":          queries.get_late_visit_rate,
    "get_deviation_count":          queries.get_deviation_count,
    "get_dataset_metadata":         queries.get_dataset_metadata,
    "get_kpi_definition":           queries.get_kpi_definition,
    "get_kpi_status_explanation":   queries.get_kpi_status_explanation,
    "get_site_risk_summary":        queries.get_site_risk_summary,
    # Phase 2
    "get_governed_data_catalog":    queries.get_governed_data_catalog,
    "get_field_profile":            queries.get_field_profile,
    # Phase 5
    "run_governed_analysis":        queries.run_governed_analysis,
    # Expanded tools
    "get_milestone_status":           queries.get_milestone_status,
    "get_regulatory_approval_status": queries.get_regulatory_approval_status,
    "get_participant_milestones":     queries.get_participant_milestones,
    "get_site_startup_timeline":      queries.get_site_startup_timeline,
    "get_protocol_versions":          queries.get_protocol_versions,
    "get_study_portfolio":            queries.get_study_portfolio,
    "get_screening_metrics":          queries.get_screening_metrics,
}


# ── Main chat function ────────────────────────────────────────────────────────

def chat(
    messages: List[Dict[str, Any]],
    api_key: Optional[str] = None,
    provider_name: Optional[str] = None,
    model: Optional[str] = None,
    dashboard_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Entry point for the governed chat.
    Explicit api_key / provider_name / model override env-var defaults.
    dashboard_context injects the current visible KPI snapshot into the system prompt.
    Returns: {response, tool_calls, evidence, governance_flags, analysis_ids, provider, model, protocol, stop_reason}
    """
    try:
        provider = get_provider(
            provider_name=provider_name,
            api_key=api_key,
            model=model,
        )
    except ValueError as exc:
        return {"error": str(exc), "response": None, "tool_calls": [], "evidence": [], "governance_flags": []}

    system_prompt = _build_system_prompt(dashboard_context)

    try:
        text, tool_calls, stop_reason = provider.complete(
            system_prompt=system_prompt,
            messages=messages,
            tools=TOOLS,
            tool_registry=TOOL_REGISTRY,
        )
    except Exception as exc:
        err_msg = str(exc)
        if "auth" in err_msg.lower() or "api_key" in err_msg.lower() or "401" in err_msg:
            err_msg = f"Authentication failed — check your API key in ⚙ Settings. Detail: {err_msg[:200]}"
        return {"error": err_msg, "response": None, "tool_calls": [], "evidence": [], "governance_flags": []}

    # Extract evidence provenance and analysis IDs from tool results
    analysis_ids: List[str] = []
    evidence: List[Dict[str, Any]] = []
    for tc in tool_calls:
        result = tc.pop("_result", None)
        if isinstance(result, dict):
            if "analysis_id" in result:
                analysis_ids.append(result["analysis_id"])
            src = result.get("source_tables") or []
            if src or result.get("refresh_timestamp"):
                ev: Dict[str, Any] = {
                    "tool": tc["tool"],
                    "kpi": result.get("kpi", tc["tool"]),
                    "source_tables": src,
                    "filters_applied": result.get("filters_applied") or {},
                    "refresh_timestamp": result.get("refresh_timestamp", REFRESH_TIMESTAMP),
                }
                if result.get("analysis_id"):
                    ev["analysis_id"] = result["analysis_id"]
                if result.get("row_count") is not None:
                    ev["row_count"] = result["row_count"]
                evidence.append(ev)

    # Post-response governance validation
    governance_flags = _validate_response(text, tool_calls)

    pinfo = active_provider_info()
    return {
        "response": text,
        "tool_calls": tool_calls,
        "evidence": evidence,
        "governance_flags": governance_flags,
        "analysis_ids": analysis_ids,
        "provider": pinfo["provider"],
        "model": pinfo["model"],
        "protocol": pinfo["protocol"],
        "stop_reason": stop_reason,
    }
