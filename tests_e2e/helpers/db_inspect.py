from __future__ import annotations

from datetime import datetime, timezone
import math
from pathlib import Path
import sqlite3
from typing import Any

URGENCY_WEIGHTS: dict[str, int] = {"low": 1, "medium": 3, "high": 5}
CATEGORIES = {"leaking_pipe", "overflowing_tank", "broken_tap", "other_water"}
STATUSES = {"submitted", "verified", "forwarded_simulated", "acknowledged", "resolved"}
LANGUAGES = {"en", "ta", "hi"}


def open_readonly(db_path: Path) -> sqlite3.Connection:
    uri = f"file:{Path(db_path).resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def list_tables(db_path: Path) -> set[str]:
    with open_readonly(db_path) as conn:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    return {str(r["name"]) for r in rows}


def get_table_columns(db_path: Path, table: str) -> list[dict[str, Any]]:
    with open_readonly(db_path) as conn:
        rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return [dict(r) for r in rows]


def get_foreign_keys(db_path: Path, table: str) -> list[dict[str, Any]]:
    with open_readonly(db_path) as conn:
        rows = conn.execute(f"PRAGMA foreign_key_list({table})").fetchall()
    return [dict(r) for r in rows]


def get_index_info(db_path: Path, table: str) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    with open_readonly(db_path) as conn:
        indexes = conn.execute(f"PRAGMA index_list({table})").fetchall()
        for idx in indexes:
            cols = conn.execute(f"PRAGMA index_info({idx['name']})").fetchall()
            result.append(
                {
                    "name": idx["name"],
                    "unique": bool(idx["unique"]),
                    "columns": [c["name"] for c in cols],
                }
            )
    return result


def fetch_all(db_path: Path, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with open_readonly(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def count_rows(db_path: Path, table: str) -> int:
    with open_readonly(db_path) as conn:
        row = conn.execute(f"SELECT COUNT(*) AS cnt FROM {table}").fetchone()
    return int(row["cnt"])


def compute_priority_score(
    urgency: str,
    report_count: int,
    created_at_iso: str,
    now_utc: datetime | None = None,
) -> float:
    now = now_utc or datetime.now(timezone.utc)
    created_dt = datetime.fromisoformat(created_at_iso.replace("Z", "+00:00"))
    days_open = max(0, (now - created_dt).days)
    return float(URGENCY_WEIGHTS[urgency] + report_count * 2 + days_open)


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))
