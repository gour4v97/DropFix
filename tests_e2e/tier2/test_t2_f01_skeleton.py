from __future__ import annotations

from datetime import datetime, timezone
import sqlite3

import httpx
import pytest

from helpers.db_inspect import count_rows
from helpers.servers import LIVE_DB_PATH, snapshot_file_state, start_backend


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f1_01_sqlite_rejects_invalid_category_and_urgency(backend_empty) -> None:
    _, db_path = backend_empty
    now = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            conn.execute(
                """
                INSERT INTO complaints (category, description, language, lat, lng, urgency, created_at)
                VALUES ('pothole', 'Road pothole', 'en', 13.08, 80.27, 'medium', ?)
                """,
                (now,),
            )

        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            conn.execute(
                """
                INSERT INTO complaints (category, description, language, lat, lng, urgency, created_at)
                VALUES ('leaking_pipe', 'Pipe leak', 'en', 13.08, 80.27, 'critical', ?)
                """,
                (now,),
            )


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f1_02_sqlite_rejects_invalid_status_and_language(backend_empty) -> None:
    _, db_path = backend_empty
    now = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            conn.execute(
                """
                INSERT INTO complaints (category, description, language, lat, lng, urgency, created_at, status)
                VALUES ('leaking_pipe', 'Pipe leak', 'en', 13.08, 80.27, 'medium', ?, 'closed')
                """,
                (now,),
            )

        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            conn.execute(
                """
                INSERT INTO complaints (category, description, language, lat, lng, urgency, created_at)
                VALUES ('leaking_pipe', 'Pipe leak', 'fr', 13.08, 80.27, 'medium', ?)
                """,
                (now,),
            )


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f1_03_duplicate_verification_rejected_and_delete_cascades(backend_empty) -> None:
    _, db_path = backend_empty
    now = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        cur = conn.execute(
            """
            INSERT INTO complaints (category, description, language, lat, lng, urgency, created_at)
            VALUES ('broken_tap', 'Tap broken near Adyar', 'en', 13.0067, 80.257, 'medium', ?)
            """,
            (now,),
        )
        comp_id = int(cur.lastrowid)
        conn.execute(
            """
            INSERT INTO status_history (complaint_id, status, changed_at, changed_by, note)
            VALUES (?, 'submitted', ?, 'system', 'initial')
            """,
            (comp_id, now),
        )
        conn.execute(
            """
            INSERT INTO verifications (complaint_id, user_id, vote, created_at)
            VALUES (?, 'citizen_1', 'confirm', ?)
            """,
            (comp_id, now),
        )

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO verifications (complaint_id, user_id, vote, created_at)
                VALUES (?, 'citizen_1', 'incorrect', ?)
                """,
                (comp_id, now),
            )

        conn.execute("DELETE FROM complaints WHERE id = ?", (comp_id,))
        conn.commit()

    assert count_rows(db_path, "complaints") == 0
    assert count_rows(db_path, "status_history") == 0
    assert count_rows(db_path, "verifications") == 0


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f1_04_restarting_backend_preserves_existing_rows(empty_db_path) -> None:
    first = start_backend(empty_db_path, demo_mode=True, llm_api_key="")
    try:
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(empty_db_path) as conn:
            conn.execute(
                """
                INSERT INTO complaints (category, description, language, lat, lng, urgency, created_at)
                VALUES ('leaking_pipe', 'Preserved complaint', 'en', 13.08, 80.27, 'high', ?)
                """,
                (now,),
            )
            conn.commit()
    finally:
        first.stop()

    second = start_backend(empty_db_path, demo_mode=True, llm_api_key="")
    try:
        res = httpx.get(f"{second.url}/health", timeout=5.0)
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "ok"
        assert data["database"] == "ok"
        assert data["complaints_count"] == 1
    finally:
        second.stop()


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f1_05_unknown_route_returns_404_without_traceback_and_preserves_live_db(
    api_empty: httpx.Client,
) -> None:
    before = snapshot_file_state(LIVE_DB_PATH)
    res = api_empty.get("/api/does-not-exist-xyz")
    assert res.status_code == 404
    body = res.json()
    assert body.get("detail") == "Not Found"
    assert "traceback" not in res.text.lower()
    after = snapshot_file_state(LIVE_DB_PATH)
    assert after == before
