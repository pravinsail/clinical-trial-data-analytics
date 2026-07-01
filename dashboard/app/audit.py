"""
Append-only audit log for governed AI chat sessions.
One JSONL entry per completed chat turn — timestamps, session ID, full response text,
evidence provenance, governance validation flags, and KPI definition fingerprint
(so any future audit can confirm which threshold version was active at the time).
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

AUDIT_LOG_PATH = Path(__file__).parent.parent / "audit_log.jsonl"


def log_turn(
    session_id: Optional[str],
    question: str,
    tool_calls: List[Dict[str, Any]],
    provider: str,
    model: str,
    stop_reason: str,
    analysis_ids: Optional[List[str]] = None,
    response_text: Optional[str] = None,
    evidence_summary: Optional[List[Dict]] = None,
    governance_flags: Optional[List[str]] = None,
    kpi_definitions_fingerprint: Optional[str] = None,
) -> None:
    """Append one entry to the audit log. Non-fatal on any write error."""
    entry = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "session_id": session_id or "anonymous",
        "question": question.replace("\n", " "),
        "response_text": (response_text or "").replace("\n", " ") if response_text else None,
        "tools_called": [
            {
                "tool": tc.get("tool"),
                "input_keys": sorted(tc.get("input", {}).keys()),
            }
            for tc in (tool_calls or [])
        ],
        "tool_count": len(tool_calls or []),
        "analysis_ids": analysis_ids or [],
        "evidence_summary": [
            {
                "tool": ev.get("tool"),
                "source_tables": ev.get("source_tables", []),
                "filters_applied": ev.get("filters_applied", {}),
                "analysis_id": ev.get("analysis_id"),
                "refresh_timestamp": ev.get("refresh_timestamp"),
            }
            for ev in (evidence_summary or [])
        ],
        "governance_flags": governance_flags or [],
        "kpi_definitions_fingerprint": kpi_definitions_fingerprint,
        "provider": provider,
        "model": model,
        "stop_reason": stop_reason,
    }
    try:
        with open(AUDIT_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception:
        pass  # audit logging must never break chat


def get_session_log(session_id: str) -> Dict[str, Any]:
    """Return all logged turns for a given session ID."""
    if not AUDIT_LOG_PATH.exists():
        return {"session_id": session_id, "turns": [], "total": 0}

    turns: List[Dict] = []
    try:
        with open(AUDIT_LOG_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                    if entry.get("session_id") == session_id:
                        turns.append(entry)
                except json.JSONDecodeError:
                    continue
    except Exception:
        pass

    return {
        "session_id": session_id,
        "turns": turns,
        "total": len(turns),
        "log_file": str(AUDIT_LOG_PATH),
    }
