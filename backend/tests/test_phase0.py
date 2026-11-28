import sqlite3
from fastapi.testclient import TestClient
import pytest

from app.db import get_connection, init_db
from app.main import app
import seed


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_dropfix.db"
    monkeypatch.setenv("DROPFIX_DB_PATH", str(db_file))
    monkeypatch.setenv("DEMO_MODE", "true")
    yield db_file


def test_schema_constraints_and_cascade():
    init_db()
    with get_connection() as conn:
        tables = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert {"complaints", "status_history", "verifications"}.issubset(tables)
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1

        # Invalid enum values must fail CHECK constraints
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO complaints (category, description, lat, lng, created_at) VALUES (?, ?, ?, ?, ?)",
                ("invalid_cat", "bad", 13.08, 80.27, "2026-11-28T00:00:00Z"),
            )

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO complaints (category, description, language, lat, lng, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("leaking_pipe", "bad lang", "fr", 13.08, 80.27, "2026-11-28T00:00:00Z"),
            )

        cur = conn.execute(
            "INSERT INTO complaints (category, description, lat, lng, created_at) VALUES (?, ?, ?, ?, ?)",
            ("leaking_pipe", "pipe leak", 13.08, 80.27, "2026-11-28T00:00:00Z"),
        )
        cid = cur.lastrowid
        conn.execute(
            "INSERT INTO status_history (complaint_id, status, changed_at) VALUES (?, ?, ?)",
            (cid, "submitted", "2026-11-28T00:00:00Z"),
        )
        conn.execute(
            "INSERT INTO verifications (complaint_id, user_id, vote, created_at) VALUES (?, ?, ?, ?)",
            (cid, "citizen_1", "confirm", "2026-11-28T00:01:00Z"),
        )

        # Duplicate verification per (complaint_id, user_id) must fail UNIQUE
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO verifications (complaint_id, user_id, vote, created_at) VALUES (?, ?, ?, ?)",
                (cid, "citizen_1", "incorrect", "2026-11-28T00:02:00Z"),
            )

        # ON DELETE CASCADE removes child rows
        conn.execute("DELETE FROM complaints WHERE id = ?", (cid,))
        assert conn.execute("SELECT COUNT(*) FROM status_history WHERE complaint_id = ?", (cid,)).fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM verifications WHERE complaint_id = ?", (cid,)).fetchone()[0] == 0


def test_health_and_cors():
    with TestClient(app) as client:
        res = client.get("/health", headers={"Origin": "http://localhost:5173"})
        assert res.status_code == 200
        assert res.headers.get("access-control-allow-origin") == "http://localhost:5173"
        assert res.json() == {
            "status": "ok",
            "database": "ok",
            "demo_mode": True,
            "complaints_count": 0,
        }


def test_seed_idempotency_and_chennai_distribution():
    first = seed.seed()
    second = seed.seed()
    assert first == 20
    assert second == 0

    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM complaints").fetchall()
        hist_count = conn.execute("SELECT COUNT(*) FROM status_history").fetchone()[0]

    assert len(rows) == 20
    assert hist_count >= 20
    assert {r["status"] for r in rows} == {"submitted", "verified", "forwarded_simulated", "acknowledged", "resolved"}
    assert {r["category"] for r in rows} == {"leaking_pipe", "overflowing_tank", "broken_tap", "other_water"}
    assert {r["language"] for r in rows} == {"en", "ta", "hi"}

    for r in rows:
        assert 12.85 <= r["lat"] <= 13.25
        assert 80.10 <= r["lng"] <= 80.35
        assert r["priority_score"] > 0

    with TestClient(app) as client:
        res = client.get("/health")
        assert res.status_code == 200
        assert res.json()["complaints_count"] == 20
