from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.db import get_connection
from app.services.duplicate import find_duplicate
from app.services.priority import compute_priority

router = APIRouter(prefix="/complaints", tags=["complaints"])

Category = Literal["leaking_pipe", "overflowing_tank", "broken_tap", "other_water"]
Status = Literal["submitted", "verified", "forwarded_simulated", "acknowledged", "resolved"]


class CreateComplaint(BaseModel):
    category: Category
    description: str
    language: Literal["en", "ta", "hi"] = "en"
    lat: float
    lng: float
    landmark: str = ""
    landmark_en: str = ""
    urgency: Literal["low", "medium", "high"] = "medium"
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class StatusUpdate(BaseModel):
    status: Status
    changed_by: str = "admin"
    note: str = ""


class VerifyBody(BaseModel):
    user_id: str
    vote: Literal["confirm", "incorrect"]


def _row_to_dict(row) -> dict:
    return dict(row) if row else None


def _days_open(created_at: str) -> float:
    dt = datetime.fromisoformat(created_at)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return max(0, (datetime.now(timezone.utc) - dt).total_seconds() / 86400)


@router.post("")
def create_complaint(body: CreateComplaint):
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        dup = find_duplicate(body.category, body.lat, body.lng, conn)
        if dup:
            new_count = dup["report_count"] + 1
            score = compute_priority(dup["urgency"], new_count, _days_open(dup["created_at"]))
            conn.execute(
                "UPDATE complaints SET report_count = ?, priority_score = ? WHERE id = ?",
                (new_count, score, dup["id"]),
            )
            updated = conn.execute("SELECT * FROM complaints WHERE id = ?", (dup["id"],)).fetchone()
            return {"merged": True, "id": dup["id"], "complaint": _row_to_dict(updated)}

        score = compute_priority(body.urgency, 1, 0)
        cur = conn.execute(
            """INSERT INTO complaints
               (category, description, language, lat, lng, landmark, landmark_en, urgency, created_at, confidence, report_count, verification_count, priority_score, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0, ?, 'submitted')""",
            (body.category, body.description, body.language, body.lat, body.lng,
             body.landmark, body.landmark_en, body.urgency, now, body.confidence, score),
        )
        new_id = cur.lastrowid
        conn.execute(
            "INSERT INTO status_history (complaint_id, status, changed_at, changed_by, note) VALUES (?, 'submitted', ?, 'citizen', 'Initial report')",
            (new_id, now),
        )
        row = conn.execute("SELECT * FROM complaints WHERE id = ?", (new_id,)).fetchone()
        return {"merged": False, "id": new_id, "complaint": _row_to_dict(row)}


@router.get("")
def list_complaints(
    category: Optional[Category] = Query(None),
    status: Optional[Status] = Query(None),
    sort_by: str = Query("priority_score"),
):
    clauses, params = [], []
    if category:
        clauses.append("category = ?"); params.append(category)
    if status:
        clauses.append("status = ?"); params.append(status)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    # Only allow sorting by known columns to prevent injection
    allowed = {"priority_score", "created_at", "report_count", "urgency", "id"}
    col = sort_by if sort_by in allowed else "priority_score"
    with get_connection() as conn:
        rows = conn.execute(f"SELECT * FROM complaints{where} ORDER BY {col} DESC", params).fetchall()
    return [_row_to_dict(r) for r in rows]


@router.get("/{complaint_id}")
def get_complaint(complaint_id: int):
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Complaint not found")
        history = conn.execute(
            "SELECT status, changed_at, changed_by, note FROM status_history WHERE complaint_id = ? ORDER BY changed_at",
            (complaint_id,),
        ).fetchall()
    result = _row_to_dict(row)
    result["history"] = [dict(h) for h in history]
    return result


@router.patch("/{complaint_id}/status")
def update_status(complaint_id: int, body: StatusUpdate):
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        row = conn.execute("SELECT id FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Complaint not found")
        conn.execute("UPDATE complaints SET status = ? WHERE id = ?", (body.status, complaint_id))
        conn.execute(
            "INSERT INTO status_history (complaint_id, status, changed_at, changed_by, note) VALUES (?, ?, ?, ?, ?)",
            (complaint_id, body.status, now, body.changed_by, body.note),
        )
        updated = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
    return _row_to_dict(updated)


@router.post("/{complaint_id}/verify")
def verify_complaint(complaint_id: int, body: VerifyBody):
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Complaint not found")
        try:
            conn.execute(
                "INSERT INTO verifications (complaint_id, user_id, vote, created_at) VALUES (?, ?, ?, ?)",
                (complaint_id, body.user_id, body.vote, now),
            )
        except Exception:
            raise HTTPException(409, "User already verified this complaint")

        confirms = conn.execute(
            "SELECT COUNT(*) FROM verifications WHERE complaint_id = ? AND vote = 'confirm'",
            (complaint_id,),
        ).fetchone()[0]
        v_count = conn.execute(
            "SELECT COUNT(*) FROM verifications WHERE complaint_id = ?", (complaint_id,),
        ).fetchone()[0]
        conn.execute("UPDATE complaints SET verification_count = ? WHERE id = ?", (v_count, complaint_id))

        status = row["status"]
        if confirms >= 3 and status == "submitted":
            status = "verified"
            conn.execute("UPDATE complaints SET status = 'verified' WHERE id = ?", (complaint_id,))
            conn.execute(
                "INSERT INTO status_history (complaint_id, status, changed_at, changed_by, note) VALUES (?, 'verified', ?, 'system', 'Auto-verified: 3+ community confirmations')",
                (complaint_id, now),
            )
    return {"verification_count": v_count, "status": status}


@router.get("/{complaint_id}/history")
def get_history(complaint_id: int):
    with get_connection() as conn:
        if not conn.execute("SELECT id FROM complaints WHERE id = ?", (complaint_id,)).fetchone():
            raise HTTPException(404, "Complaint not found")
        rows = conn.execute(
            "SELECT status, changed_at, changed_by, note FROM status_history WHERE complaint_id = ? ORDER BY changed_at",
            (complaint_id,),
        ).fetchall()
    return [dict(r) for r in rows]
