from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, field_validator

from app.auth import current_user, require_admin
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
    lat: float = Field(ge=-90.0, le=90.0)
    lng: float = Field(ge=-180.0, le=180.0)
    landmark: str = ""
    landmark_en: str = ""
    urgency: Literal["low", "medium", "high"] = "medium"
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    confirmed: bool = True

    @field_validator("description")
    @classmethod
    def non_empty_description(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("description must not be blank")
        return v.strip()


class StatusUpdate(BaseModel):
    status: Status
    changed_by: str = "admin"
    note: str = ""


class VerifyBody(BaseModel):
    user_id: str = "token"
    vote: Literal["confirm", "incorrect"]

    @field_validator("user_id")
    @classmethod
    def non_empty_user_id(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("user_id must not be blank")
        return v.strip()


def _row_to_dict(row) -> dict:
    return dict(row) if row else None


def _with_priority(row) -> dict:
    d = _row_to_dict(row)
    d["priority_score"] = compute_priority(d["urgency"], d["report_count"], _days_open(d["created_at"]))
    return d


def _days_open(created_at: str) -> int:
    dt = datetime.fromisoformat(created_at)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return max(0, (datetime.now(timezone.utc) - dt).days)


@router.post("")
def create_complaint(body: CreateComplaint, response: Response):
    if body.confidence < 0.6 and not body.confirmed:
        raise HTTPException(status_code=400, detail="Confirmation required when confidence < 0.6")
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
            return {**_row_to_dict(updated), "merged": True}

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
        response.status_code = status.HTTP_201_CREATED
        return {**_row_to_dict(row), "merged": False}


@router.get("")
def list_complaints(
    category: Optional[Category] = Query(None),
    status: Optional[Status] = Query(None),
    sort: Optional[Literal["priority", "newest"]] = Query(None),
    sort_by: str = Query("priority_score"),
):
    clauses, params = [], []
    if category:
        clauses.append("category = ?"); params.append(category)
    if status:
        clauses.append("status = ?"); params.append(status)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    if sort == "newest":
        order = "created_at DESC, id DESC"
    elif sort == "priority":
        order = "priority_score DESC"
    else:
        # Only allow sorting by known columns to prevent injection
        allowed = {"priority_score", "created_at", "report_count", "urgency", "id"}
        col = sort_by if sort_by in allowed else "priority_score"
        order = f"{col} DESC"
    with get_connection() as conn:
        rows = conn.execute(f"SELECT * FROM complaints{where} ORDER BY {order}", params).fetchall()
    items = [_with_priority(r) for r in rows]
    if order == "priority_score DESC":
        items.sort(key=lambda x: x["priority_score"], reverse=True)
    return items


@router.get("/{complaint_id}")
def get_complaint(complaint_id: int):
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Complaint not found")
        history = conn.execute(
            "SELECT status, changed_at, changed_by, note FROM status_history WHERE complaint_id = ? ORDER BY changed_at ASC, id ASC",
            (complaint_id,),
        ).fetchall()
    result = _with_priority(row)
    hist_list = [dict(h) for h in history]
    result["status_history"] = hist_list
    result["history"] = hist_list
    return result


@router.patch("/{complaint_id}/status")
def update_status(complaint_id: int, body: StatusUpdate, _: dict = Depends(require_admin)):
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
def verify_complaint(complaint_id: int, body: VerifyBody, user: dict = Depends(current_user)):
    voter_id = f"user_{user['id']}"
    now = datetime.now(timezone.utc).isoformat()
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Complaint not found")
        try:
            conn.execute(
                "INSERT INTO verifications (complaint_id, user_id, vote, created_at) VALUES (?, ?, ?, ?)",
                (complaint_id, voter_id, body.vote, now),
            )
        except Exception:
            raise HTTPException(409, "User already verified this complaint")

        v_count = conn.execute(
            "SELECT COUNT(*) FROM verifications WHERE complaint_id = ? AND vote = 'confirm'",
            (complaint_id,),
        ).fetchone()[0]
        conn.execute("UPDATE complaints SET verification_count = ? WHERE id = ?", (v_count, complaint_id))

        status = row["status"]
        promoted = False
        if v_count >= 3 and status == "submitted":
            status = "verified"
            promoted = True
            conn.execute("UPDATE complaints SET status = 'verified' WHERE id = ?", (complaint_id,))
            conn.execute(
                "INSERT INTO status_history (complaint_id, status, changed_at, changed_by, note) VALUES (?, 'verified', ?, 'system', 'Auto-verified: 3+ community confirmations')",
                (complaint_id, now),
            )
    return {"id": complaint_id, "verification_count": v_count, "status": status, "promoted": promoted}


@router.get("/{complaint_id}/history")
def get_history(complaint_id: int):
    with get_connection() as conn:
        if not conn.execute("SELECT id FROM complaints WHERE id = ?", (complaint_id,)).fetchone():
            raise HTTPException(404, "Complaint not found")
        rows = conn.execute(
            "SELECT status, changed_at, changed_by, note FROM status_history WHERE complaint_id = ? ORDER BY changed_at ASC, id ASC",
            (complaint_id,),
        ).fetchall()
    return [dict(r) for r in rows]
