"""
FastAPI application — serves dashboard API endpoints and frontend static files.
"""
import asyncio
import hashlib
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .database import get_connection, query_db
from . import queries, audit
from .ai_chat import chat as ai_chat
from .providers import active_provider_info, PROVIDER_INFO

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"

CHAT_TIMEOUT_SECONDS = 120

# Fingerprint of kpi_definitions at startup — stored in every audit entry so
# future governance audits can confirm which threshold version was active.
_KPI_DEFINITIONS_FINGERPRINT: str = ""


def _compute_kpi_fingerprint() -> str:
    rows = query_db(
        "SELECT kpi_name, calculation_logic, interpretation_rule "
        "FROM kpi_definitions ORDER BY kpi_name"
    )
    return hashlib.md5(str(rows).encode()).hexdigest()[:12]


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _KPI_DEFINITIONS_FINGERPRINT
    print("Loading mock dataset into SQLite...")
    get_connection()
    _KPI_DEFINITIONS_FINGERPRINT = _compute_kpi_fingerprint()
    print("Server ready.")
    yield


app = FastAPI(
    title="Clinical Trial Analytics Dashboard",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8000", "http://localhost:8000"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


# ── Dashboard KPI summary (powers the 8 KPI cards) ──────────────────────────

@app.get("/api/kpis/summary")
async def kpi_summary():
    enrollment = queries.get_enrollment_gap()
    open_q = queries.get_open_query_count()
    med_age = queries.get_median_query_age()
    sfr = queries.get_screen_failure_rate()
    activation = queries.get_activation_delay()
    late_visit = queries.get_late_visit_rate()
    deviations = queries.get_deviation_count()

    gaps = [r["enrollment_gap_cumulative"] for r in enrollment["data"]]
    min_gap = min(gaps) if gaps else 0
    enroll_rag = "Red" if min_gap <= -8 else ("Yellow" if min_gap <= -3 else "Green")

    q_total = open_q["total_open"]
    q_rag = "Red" if q_total > 80 else ("Yellow" if q_total > 40 else "Green")

    return {
        "refresh_timestamp": "2026-06-01 09:00 Europe/Berlin",
        "study_id": "MOCK-TROPION-B01",
        "cards": [
            {
                "kpi": "Enrollment Gap",
                "value": min_gap,
                "display": f"{min_gap:+d}",
                "unit": "subjects (worst country, May 2026)",
                "rag": enroll_rag,
                "detail": f"{len([g for g in gaps if g <= -8])} countries behind ≥8",
            },
            {
                "kpi": "Open Queries",
                "value": q_total,
                "display": str(q_total),
                "unit": "open queries",
                "rag": q_rag,
                "detail": f"Across {len(open_q['data'])} sites",
            },
            {
                "kpi": "Median Query Age",
                "value": med_age["overall_median_days"],
                "display": f"{med_age['overall_median_days']}d",
                "unit": "days (open queries)",
                "rag": "Red" if med_age["overall_median_days"] > 30 else (
                    "Yellow" if med_age["overall_median_days"] > 15 else "Green"
                ),
                "detail": f"{len([r for r in med_age['data'] if r['rag_status'] == 'Red'])} sites >30d",
            },
            {
                "kpi": "Screen Failure Rate",
                "value": sfr["overall_rate_pct"],
                "display": f"{sfr['overall_rate_pct']}%",
                "unit": "overall",
                "rag": "Red" if sfr["overall_rate_pct"] > 18 else (
                    "Yellow" if sfr["overall_rate_pct"] >= 12 else "Green"
                ),
                "detail": f"{sfr['total_failed']} of {sfr['total_screened']} screened",
            },
            {
                "kpi": "Activation Delay",
                "value": activation["sites_red_21_plus"],
                "display": str(activation["sites_red_21_plus"]),
                "unit": "sites ≥21 days late",
                "rag": "Red" if activation["sites_red_21_plus"] >= 4 else (
                    "Yellow" if activation["sites_red_21_plus"] > 0 else "Green"
                ),
                "detail": f"{activation['sites_yellow_10_to_20']} sites 10–20 days late",
            },
            {
                "kpi": "Late Visit Rate",
                "value": late_visit["overall_late_rate_pct"],
                "display": f"{late_visit['overall_late_rate_pct']}%",
                "unit": "visits non-compliant",
                "rag": "Red" if late_visit["overall_late_rate_pct"] > 15 else (
                    "Yellow" if late_visit["overall_late_rate_pct"] >= 8 else "Green"
                ),
                "detail": f"Of {late_visit['total_evaluated_visits']} evaluated visits",
            },
            {
                "kpi": "Protocol Deviations",
                "value": deviations["total_deviations"],
                "display": str(deviations["total_deviations"]),
                "unit": "total deviations",
                "rag": "Red" if deviations["total_critical"] > 0 else "Yellow",
                "detail": f"{deviations['total_critical']} critical · {deviations['total_major']} major",
            },
            {
                "kpi": "Data Freshness",
                "value": "2026-06-01",
                "display": "2026-06-01",
                "unit": "last refresh",
                "rag": "Green",
                "detail": "09:00 Europe/Berlin",
            },
        ],
    }


# ── Enrollment trend (line chart data) ──────────────────────────────────────

@app.get("/api/enrollment/trend")
async def enrollment_trend():
    rows = query_db("""
        SELECT country, month_start,
               planned_cumulative_enrollment, actual_cumulative_enrollment,
               enrollment_gap_cumulative, country_risk_status
        FROM enrollment_plan
        ORDER BY month_start, country
    """)

    months = sorted(set(r["month_start"] for r in rows))
    country_data = {}
    for r in rows:
        c = r["country"]
        if c not in country_data:
            country_data[c] = {"planned": [], "actual": [], "gap": [], "risk": []}
        country_data[c]["planned"].append(r["planned_cumulative_enrollment"])
        country_data[c]["actual"].append(r["actual_cumulative_enrollment"])
        country_data[c]["gap"].append(r["enrollment_gap_cumulative"])
        country_data[c]["risk"].append(r["country_risk_status"])

    totals = {"planned": [], "actual": []}
    for m in months:
        month_rows = [r for r in rows if r["month_start"] == m]
        totals["planned"].append(sum(r["planned_cumulative_enrollment"] for r in month_rows))
        totals["actual"].append(sum(r["actual_cumulative_enrollment"] for r in month_rows))

    return {"months": months, "totals": totals, "by_country": country_data}


# ── Sites ────────────────────────────────────────────────────────────────────

@app.get("/api/sites")
async def sites(country: Optional[str] = None):
    return queries.get_site_risk_summary(country=country)


# ── Query aging ──────────────────────────────────────────────────────────────

@app.get("/api/queries/aging")
async def query_aging():
    rows = query_db("""
        SELECT aging_bucket, COUNT(*) AS count
        FROM queries
        WHERE query_status != 'Closed'
        GROUP BY aging_bucket
        ORDER BY aging_bucket
    """)
    by_country = query_db("""
        SELECT country,
               COUNT(*) AS open_count,
               ROUND(AVG(age_days), 1) AS avg_age,
               MAX(age_days) AS max_age
        FROM queries
        WHERE query_status != 'Closed'
        GROUP BY country
        ORDER BY open_count DESC
    """)
    return {"by_bucket": rows, "by_country": by_country}


# ── Screen failures ──────────────────────────────────────────────────────────

@app.get("/api/screen-failures")
async def screen_failures():
    return queries.get_screen_failure_rate()


# ── Deviations ───────────────────────────────────────────────────────────────

@app.get("/api/deviations")
async def deviations():
    rows = query_db("""
        SELECT country, severity, deviation_status, COUNT(*) AS count
        FROM deviations
        GROUP BY country, severity, deviation_status
        ORDER BY country, severity
    """)
    return {"data": rows}


# ── Executive and expanded operational views ────────────────────────────────

@app.get("/api/executive-summary")
async def executive_summary():
    return queries.get_executive_summary()


@app.get("/api/milestones")
async def milestones():
    return queries.get_milestone_overview()


@app.get("/api/regulatory")
async def regulatory():
    return queries.get_regulatory_overview()


@app.get("/api/startup")
async def startup():
    return queries.get_startup_overview()


@app.get("/api/protocol")
async def protocol():
    return queries.get_protocol_versions()


@app.get("/api/portfolio")
async def portfolio():
    data = queries.get_study_portfolio()
    data["participant_milestones"] = queries.get_participant_milestones()["data"]
    return data


@app.get("/api/validation")
async def validation_status():
    return queries.get_workspace_validation_status()


# ── New visualisation endpoints ──────────────────────────────────────────────

@app.get("/api/map/country-rag")
async def country_map():
    return queries.get_country_map_data()


@app.get("/api/subjects/pipeline")
async def subject_pipeline():
    return queries.get_subject_pipeline()


@app.get("/api/deviations/categories")
async def deviation_categories():
    return queries.get_deviation_categories()


@app.get("/api/enrollment/velocity")
async def enrollment_velocity():
    return queries.get_enrollment_velocity()


# ── Provider info ────────────────────────────────────────────────────────────

@app.get("/api/provider")
async def provider_info():
    info = active_provider_info()
    return {
        "active": info,
        "available": {
            name: {
                "key_env": v["key_env"],
                "default_model": v["default_model"],
                "protocol": v["protocol"],
            }
            for name, v in PROVIDER_INFO.items()
        },
        "switch_hint": "Set AI_PROVIDER=anthropic|openai|kimi + matching API key env var",
    }


# ── AI Chat ──────────────────────────────────────────────────────────────────

class ChatMessage(BaseModel):
    role: str
    content: str = Field(..., max_length=4000)


class ChatRequest(BaseModel):
    messages: List[ChatMessage] = Field(..., min_length=1, max_length=30)
    api_key: Optional[str] = Field(None, max_length=200)
    provider: Optional[str] = Field(None, max_length=20)
    model: Optional[str] = Field(None, max_length=80)
    session_id: Optional[str] = Field(None, max_length=100)
    dashboard_context: Optional[Dict[str, Any]] = None


@app.post("/api/chat")
async def chat_endpoint(request: ChatRequest):
    has_request_key = bool(request.api_key and request.api_key.strip())
    has_env_key = any(os.environ.get(v["key_env"]) for v in PROVIDER_INFO.values())

    if not has_request_key and not has_env_key:
        raise HTTPException(
            status_code=400,
            detail=(
                "No API key found. Enter your API key in the dashboard settings panel "
                "(⚙ icon in the chat header) or set an environment variable before starting the server."
            ),
        )

    msgs = [{"role": m.role, "content": m.content} for m in request.messages]

    try:
        result = await asyncio.wait_for(
            asyncio.get_event_loop().run_in_executor(
                None,
                lambda: ai_chat(
                    msgs,
                    api_key=request.api_key or None,
                    provider_name=request.provider or None,
                    model=request.model or None,
                    dashboard_context=request.dashboard_context or None,
                ),
            ),
            timeout=CHAT_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=504,
            detail=f"The AI response timed out after {CHAT_TIMEOUT_SECONDS}s. Please try a simpler question.",
        )

    if result.get("error"):
        raise HTTPException(status_code=422, detail=result["error"])

    # Audit log — non-fatal
    last_user_msg = next(
        (m["content"] for m in reversed(msgs) if m["role"] == "user"), ""
    )
    audit.log_turn(
        session_id=request.session_id,
        question=last_user_msg,
        tool_calls=result.get("tool_calls", []),
        provider=result.get("provider", ""),
        model=result.get("model", ""),
        stop_reason=result.get("stop_reason", ""),
        analysis_ids=result.get("analysis_ids", []),
        response_text=result.get("response"),
        evidence_summary=result.get("evidence", []),
        governance_flags=result.get("governance_flags", []),
        kpi_definitions_fingerprint=_KPI_DEFINITIONS_FINGERPRINT,
    )

    return result


# ── Audit session export ─────────────────────────────────────────────────────

@app.get("/api/chat/session-export")
async def session_export(session_id: str = Query(..., max_length=100)):
    return audit.get_session_log(session_id)


# ── Frontend static files ────────────────────────────────────────────────────

@app.get("/")
async def serve_index():
    return FileResponse(FRONTEND_DIR / "index.html")


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
