"""
SQLite-backed store for PS-02:
- Plot-level risk reports (for hotspot map & scouting prioritization)
- Agronomist / expert confirmation & label feedback loop
- Follow-up monitoring logs & next check-in scheduling
"""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

DB_PATH = os.environ.get("FASALMITR_CASES_DB", "fasalmitr_cases.db")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _conn() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_cases_db() -> None:
    with _conn() as con:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS risk_cases (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                village TEXT,
                plot_id TEXT,
                lat REAL,
                lon REAL,
                crop TEXT NOT NULL,
                growth_stage TEXT NOT NULL,
                risk_score REAL NOT NULL,
                risk_level TEXT NOT NULL,
                likely_stress_type TEXT NOT NULL,
                confidence REAL NOT NULL,
                uncertainty_flag INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending_review',
                vision_json TEXT NOT NULL,
                assessment_json TEXT NOT NULL,
                farmer_notes TEXT,
                expert_label TEXT,
                expert_notes TEXT,
                reviewed_by TEXT,
                reviewed_at TEXT,
                next_check_in TEXT
            )
            """
        )
        # Safe migration for existing databases created before next_check_in existed
        cols = {r["name"] for r in con.execute("PRAGMA table_info(risk_cases)").fetchall()}
        if "next_check_in" not in cols:
            con.execute("ALTER TABLE risk_cases ADD COLUMN next_check_in TEXT")

        con.execute(
            """
            CREATE TABLE IF NOT EXISTS follow_ups (
                id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                outcome TEXT NOT NULL,
                notes TEXT,
                FOREIGN KEY (case_id) REFERENCES risk_cases (id)
            )
            """
        )


def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    keys = row.keys()
    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "village": row["village"],
        "plot_id": row["plot_id"],
        "lat": row["lat"],
        "lon": row["lon"],
        "crop": row["crop"],
        "growth_stage": row["growth_stage"],
        "risk_score": row["risk_score"],
        "risk_level": row["risk_level"],
        "likely_stress_type": row["likely_stress_type"],
        "confidence": row["confidence"],
        "uncertainty_flag": bool(row["uncertainty_flag"]),
        "status": row["status"],
        "vision": json.loads(row["vision_json"]),
        "assessment": json.loads(row["assessment_json"]),
        "farmer_notes": row["farmer_notes"],
        "expert_label": row["expert_label"],
        "expert_notes": row["expert_notes"],
        "reviewed_by": row["reviewed_by"],
        "reviewed_at": row["reviewed_at"],
        "next_check_in": row["next_check_in"] if "next_check_in" in keys else None,
    }


def save_case(
    *,
    crop: str,
    growth_stage: str,
    vision: Dict[str, Any],
    assessment: Dict[str, Any],
    village: Optional[str] = None,
    plot_id: Optional[str] = None,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    farmer_notes: Optional[str] = None,
) -> Dict[str, Any]:
    init_cases_db()
    case_id = str(uuid.uuid4())[:8]
    status = "pending_review" if assessment.get("requires_expert_review") else "auto_logged"
    with _conn() as con:
        con.execute(
            """
            INSERT INTO risk_cases (
                id, created_at, village, plot_id, lat, lon,
                crop, growth_stage, risk_score, risk_level, likely_stress_type,
                confidence, uncertainty_flag, status,
                vision_json, assessment_json, farmer_notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                case_id,
                _utc_now(),
                village or "Unknown Village",
                plot_id or f"PLOT-{case_id[:4].upper()}",
                lat,
                lon,
                crop,
                growth_stage,
                float(assessment["risk_score"]),
                assessment["risk_level"],
                assessment["likely_stress_type"],
                float(assessment["confidence"]),
                1 if assessment.get("uncertainty_flag") else 0,
                status,
                json.dumps(vision),
                json.dumps(assessment),
                farmer_notes or "",
            ),
        )
    return get_case(case_id)  # type: ignore[return-value]


def get_case(case_id: str) -> Optional[Dict[str, Any]]:
    init_cases_db()
    with _conn() as con:
        row = con.execute("SELECT * FROM risk_cases WHERE id = ?", (case_id,)).fetchone()
        if not row:
            return None
        case = _row_to_dict(row)
        fu_rows = con.execute(
            "SELECT id, created_at, outcome, notes FROM follow_ups WHERE case_id = ? ORDER BY created_at DESC",
            (case_id,),
        ).fetchall()
        case["follow_ups"] = [dict(r) for r in fu_rows]
        return case


def list_cases(status: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
    init_cases_db()
    with _conn() as con:
        if status:
            rows = con.execute(
                "SELECT * FROM risk_cases WHERE status = ? ORDER BY risk_score DESC, created_at DESC LIMIT ?",
                (status, limit),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT * FROM risk_cases ORDER BY risk_score DESC, created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()

        out: List[Dict[str, Any]] = []
        for r in rows:
            case = _row_to_dict(r)
            fu_rows = con.execute(
                "SELECT id, created_at, outcome, notes FROM follow_ups WHERE case_id = ? ORDER BY created_at DESC",
                (case["id"],),
            ).fetchall()
            case["follow_ups"] = [dict(fu) for fu in fu_rows]
            out.append(case)
        return out


def confirm_case(
    case_id: str,
    *,
    expert_label: str,
    expert_notes: str,
    reviewed_by: str,
    new_status: str = "confirmed",
    next_check_in: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    init_cases_db()
    with _conn() as con:
        cur = con.execute(
            """
            UPDATE risk_cases
            SET expert_label = ?, expert_notes = ?, reviewed_by = ?, reviewed_at = ?, status = ?, next_check_in = ?
            WHERE id = ?
            """,
            (expert_label, expert_notes, reviewed_by, _utc_now(), new_status, next_check_in or None, case_id),
        )
        if cur.rowcount == 0:
            return None
    return get_case(case_id)


def add_follow_up(
    case_id: str,
    *,
    outcome: str,
    notes: str,
    next_check_in: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    init_cases_db()
    with _conn() as con:
        exists = con.execute("SELECT 1 FROM risk_cases WHERE id = ?", (case_id,)).fetchone()
        if not exists:
            return None
        con.execute(
            "INSERT INTO follow_ups (id, case_id, created_at, outcome, notes) VALUES (?, ?, ?, ?, ?)",
            (str(uuid.uuid4())[:8], case_id, _utc_now(), outcome, notes),
        )
        new_status = "resolved" if outcome == "resolved" else "monitoring"
        con.execute(
            "UPDATE risk_cases SET status = ?, next_check_in = ? WHERE id = ?",
            (new_status, next_check_in or None, case_id),
        )
    return get_case(case_id)


def get_hotspots() -> List[Dict[str, Any]]:
    """Aggregate plot cases by village for scouting prioritization."""
    cases = list_cases(limit=500)
    buckets: Dict[str, Dict[str, Any]] = {}
    for c in cases:
        key = c["village"] or "Unknown Village"
        b = buckets.setdefault(
            key,
            {
                "village": key,
                "case_count": 0,
                "high_risk_count": 0,
                "pending_review_count": 0,
                "max_risk_score": 0.0,
                "avg_risk_score": 0.0,
                "lat": c["lat"],
                "lon": c["lon"],
                "top_crops": set(),
                "scouting_priority": "low",
            },
        )
        b["case_count"] += 1
        if c["risk_level"] == "high":
            b["high_risk_count"] += 1
        if c["status"] == "pending_review":
            b["pending_review_count"] += 1
        b["max_risk_score"] = max(b["max_risk_score"], c["risk_score"])
        b["avg_risk_score"] += c["risk_score"]
        b["top_crops"].add(c["crop"])

    out: List[Dict[str, Any]] = []
    for b in buckets.values():
        b["avg_risk_score"] = round(b["avg_risk_score"] / b["case_count"], 3)
        b["top_crops"] = sorted(b["top_crops"])
        if b["high_risk_count"] >= 2 or b["max_risk_score"] >= 0.75:
            b["scouting_priority"] = "urgent"
        elif b["high_risk_count"] == 1 or b["avg_risk_score"] >= 0.45:
            b["scouting_priority"] = "moderate"
        else:
            b["scouting_priority"] = "low"
        out.append(b)

    out.sort(key=lambda x: (x["max_risk_score"], x["high_risk_count"]), reverse=True)
    return out