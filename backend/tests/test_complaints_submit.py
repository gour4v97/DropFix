from datetime import datetime, timedelta, timezone
import math

from fastapi.testclient import TestClient
import pytest

from app.db import get_connection
from app.main import app
from app.services.duplicate import haversine


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_complaints_submit.db"
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setenv("DROPFIX_DB_PATH", str(db_file))
    monkeypatch.setenv("DEMO_MODE", "true")
    yield db_file


def _base_payload(**overrides) -> dict:
    payload = {
        "category": "leaking_pipe",
        "description": "Pipe leaking near Anna Nagar tower",
        "language": "en",
        "lat": 13.0827,
        "lng": 80.2707,
        "landmark": "Anna Nagar tower",
        "landmark_en": "Anna Nagar tower",
        "urgency": "medium",
        "confidence": 0.9,
    }
    payload.update(overrides)
    return payload


def _offset_lat(lat: float, meters: float) -> float:
    return lat + math.degrees(meters / 6_371_000)


def test_create_complaint_new_insert_returns_201_flat_and_history():
    with TestClient(app) as client:
        res = client.post("/complaints", json=_base_payload(urgency="high"))
    assert res.status_code == 201
    data = res.json()
    assert data["merged"] is False
    assert isinstance(data["id"], int)
    assert data["category"] == "leaking_pipe"
    assert data["description"] == "Pipe leaking near Anna Nagar tower"
    assert data["language"] == "en"
    assert data["status"] == "submitted"
    assert data["report_count"] == 1
    assert data["verification_count"] == 0
    # high(5) + 1*2 + 0 days = 7
    assert data["priority_score"] == 7

    with get_connection() as conn:
        history = conn.execute(
            "SELECT status, changed_by, note FROM status_history WHERE complaint_id = ?",
            (data["id"],),
        ).fetchall()
    assert len(history) == 1
    assert history[0]["status"] == "submitted"


def test_create_complaint_low_confidence_confirmation_guard():
    with TestClient(app) as client:
        blocked = client.post(
            "/complaints",
            json=_base_payload(confidence=0.59, confirmed=False),
        )
        assert blocked.status_code == 400
        assert blocked.json()["detail"] == "Confirmation required when confidence < 0.6"

        ok_confirmed = client.post(
            "/complaints",
            json=_base_payload(lat=13.0900, confidence=0.59, confirmed=True),
        )
        assert ok_confirmed.status_code == 201

        ok_boundary = client.post(
            "/complaints",
            json=_base_payload(lat=13.1000, confidence=0.6, confirmed=False),
        )
        assert ok_boundary.status_code == 201

        ok_default = client.post(
            "/complaints",
            json=_base_payload(lat=13.1100, confidence=0.59),
        )
        assert ok_default.status_code == 201


def test_duplicate_merge_within_100m_and_boundary():
    base_lat, base_lng = 13.0827, 80.2707
    lat_99 = _offset_lat(base_lat, 99.0)
    lat_100 = _offset_lat(base_lat, 99.9999)
    lat_101 = _offset_lat(base_lat, 101.0)

    assert haversine(base_lat, base_lng, lat_99, base_lng) <= 100.0
    assert haversine(base_lat, base_lng, lat_100, base_lng) <= 100.0
    assert haversine(base_lat, base_lng, lat_101, base_lng) > 100.0

    with TestClient(app) as client:
        first = client.post("/complaints", json=_base_payload(lat=base_lat, lng=base_lng, urgency="low"))
        assert first.status_code == 201
        cid = first.json()["id"]
        assert first.json()["priority_score"] == 3  # low(1) + 1*2 + 0

        merge_99 = client.post("/complaints", json=_base_payload(lat=lat_99, lng=base_lng))
        assert merge_99.status_code == 200
        m99 = merge_99.json()
        assert m99["merged"] is True
        assert m99["id"] == cid
        assert m99["report_count"] == 2
        assert m99["priority_score"] == 5  # low(1) + 2*2 + 0

        merge_100 = client.post("/complaints", json=_base_payload(lat=lat_100, lng=base_lng))
        assert merge_100.status_code == 200
        m100 = merge_100.json()
        assert m100["merged"] is True
        assert m100["id"] == cid
        assert m100["report_count"] == 3
        assert m100["priority_score"] == 7  # low(1) + 3*2 + 0

        non_merge_101 = client.post("/complaints", json=_base_payload(lat=lat_101, lng=base_lng))
        assert non_merge_101.status_code == 201
        nm = non_merge_101.json()
        assert nm["merged"] is False
        assert nm["id"] != cid

    with get_connection() as conn:
        history = conn.execute(
            "SELECT status, changed_by, note FROM status_history WHERE complaint_id = ? ORDER BY id",
            (cid,),
        ).fetchall()
    assert len(history) == 1
    assert history[0]["status"] == "submitted"


def test_duplicate_merge_picks_nearest_candidate():
    base_lat, base_lng = 13.0827, 80.2707
    lat_80 = _offset_lat(base_lat, 80.0)
    lat_15 = _offset_lat(base_lat, -15.0)
    now = datetime.now(timezone.utc).isoformat()

    with TestClient(app) as client:
        with get_connection() as conn:
            cur_a = conn.execute(
                """INSERT INTO complaints
                   (category, description, language, lat, lng, landmark, landmark_en, urgency, created_at, confidence, report_count, verification_count, priority_score, status)
                   VALUES ('broken_tap', 'Farther tap', 'en', ?, ?, 'Far', 'Far', 'medium', ?, 0.9, 1, 0, 5, 'submitted')""",
                (lat_80, base_lng, now),
            )
            id_a = cur_a.lastrowid
            cur_b = conn.execute(
                """INSERT INTO complaints
                   (category, description, language, lat, lng, landmark, landmark_en, urgency, created_at, confidence, report_count, verification_count, priority_score, status)
                   VALUES ('broken_tap', 'Closer tap', 'en', ?, ?, 'Near', 'Near', 'medium', ?, 0.9, 1, 0, 5, 'submitted')""",
                (lat_15, base_lng, now),
            )
            id_b = cur_b.lastrowid

        res = client.post(
            "/complaints",
            json=_base_payload(category="broken_tap", lat=base_lat, lng=base_lng),
        )
    assert res.status_code == 200
    data = res.json()
    assert data["merged"] is True
    assert data["id"] == id_b
    assert data["id"] != id_a
    assert data["report_count"] == 2


def test_resolved_and_different_category_do_not_merge():
    base_lat, base_lng = 13.0827, 80.2707
    with TestClient(app) as client:
        first = client.post("/complaints", json=_base_payload(lat=base_lat, lng=base_lng))
        assert first.status_code == 201
        cid = first.json()["id"]

        # Different category at 0m -> new complaint
        diff_cat = client.post(
            "/complaints",
            json=_base_payload(category="overflowing_tank", lat=base_lat, lng=base_lng),
        )
        assert diff_cat.status_code == 201
        assert diff_cat.json()["merged"] is False
        assert diff_cat.json()["id"] != cid

        # Mark first complaint resolved -> new leaking_pipe at 0m does not merge
        admin_tok = client.post("/auth/login", json={"email": "admin@dropfix.demo", "password": "admin123"}).json()["token"]
        patch = client.patch(
            f"/complaints/{cid}/status",
            json={"status": "resolved", "note": "Fixed"},
            headers={"Authorization": f"Bearer {admin_tok}"},
        )
        assert patch.status_code == 200

        after_resolved = client.post("/complaints", json=_base_payload(lat=base_lat, lng=base_lng))
        assert after_resolved.status_code == 201
        assert after_resolved.json()["merged"] is False
        assert after_resolved.json()["id"] != cid


def test_days_open_priority_calculation_on_merge():
    base_lat, base_lng = 13.0827, 80.2707
    three_days_ago = (datetime.now(timezone.utc) - timedelta(days=3, hours=2)).isoformat()

    with TestClient(app) as client:
        with get_connection() as conn:
            cur = conn.execute(
                """INSERT INTO complaints
                   (category, description, language, lat, lng, landmark, landmark_en, urgency, created_at, confidence, report_count, verification_count, priority_score, status)
                   VALUES ('leaking_pipe', 'Old leak', 'en', ?, ?, 'Tower', 'Tower', 'high', ?, 0.9, 1, 0, 10, 'submitted')""",
                (base_lat, base_lng, three_days_ago),
            )
            cid = cur.lastrowid

        res = client.post(
            "/complaints",
            json=_base_payload(lat=_offset_lat(base_lat, 10.0), lng=base_lng),
        )
    assert res.status_code == 200
    data = res.json()
    assert data["merged"] is True
    assert data["id"] == cid
    assert data["report_count"] == 2
    # high(5) + 2*2 + 3 days = 12
    assert data["priority_score"] == 12


@pytest.mark.parametrize(
    "overrides",
    [
        {"lat": -90.1},
        {"lat": 90.1},
        {"lng": -180.1},
        {"lng": 180.1},
        {"category": "invalid_cat"},
        {"language": "fr"},
        {"urgency": "critical"},
        {"confidence": -0.1},
        {"confidence": 1.1},
        {"description": "   \t\n "},
    ],
)
def test_create_complaint_validation_422(overrides: dict):
    with TestClient(app) as client:
        res = client.post("/complaints", json=_base_payload(**overrides))
    assert res.status_code == 422


def test_verify_complaint_counts_only_confirm_votes():
    with TestClient(app) as client:
        created = client.post("/complaints", json=_base_payload())
        cid = created.json()["id"]

        u1 = client.post("/auth/login", json={"email": "citizen@dropfix.demo", "password": "citizen123"}).json()
        u2 = client.post("/auth/register", json={"name": "U2", "email": "u2@dropfix.demo", "password": "secret1"}).json()

        r_inc = client.post(
            f"/complaints/{cid}/verify",
            json={"user_id": "ignored", "vote": "incorrect"},
            headers={"Authorization": f"Bearer {u1['token']}"},
        )
        assert r_inc.status_code == 200
        assert r_inc.json()["verification_count"] == 0
        assert r_inc.json()["promoted"] is False

        r_c1 = client.post(
            f"/complaints/{cid}/verify",
            json={"user_id": "ignored", "vote": "confirm"},
            headers={"Authorization": f"Bearer {u2['token']}"},
        )
        assert r_c1.status_code == 200
        assert r_c1.json()["verification_count"] == 1

    with get_connection() as conn:
        votes = conn.execute(
            "SELECT user_id, vote FROM verifications WHERE complaint_id = ? ORDER BY id",
            (cid,),
        ).fetchall()
    assert [(v["user_id"], v["vote"]) for v in votes] == [
        (f"user_{u1['user']['id']}", "incorrect"),
        (f"user_{u2['user']['id']}", "confirm"),
    ]


def test_list_and_get_recompute_priority_without_db_write():
    three_days_ago = (datetime.now(timezone.utc) - timedelta(days=3, hours=2)).isoformat()
    with TestClient(app) as client:
        with get_connection() as conn:
            cur = conn.execute(
                """INSERT INTO complaints
                   (category, description, language, lat, lng, landmark, landmark_en, urgency, created_at, confidence, report_count, verification_count, priority_score, status)
                   VALUES ('leaking_pipe', 'Stale score', 'en', 13.0827, 80.2707, 'Tower', 'Tower', 'high', ?, 0.9, 1, 0, 1, 'submitted')""",
                (three_days_ago,),
            )
            cid = cur.lastrowid

        listed = client.get("/complaints")
        assert listed.status_code == 200
        # high(5) + 1*2 + 3 days = 10
        assert listed.json()[0]["priority_score"] == 10

        fetched = client.get(f"/complaints/{cid}")
        assert fetched.status_code == 200
        assert fetched.json()["priority_score"] == 10

    with get_connection() as conn:
        stored = conn.execute("SELECT priority_score FROM complaints WHERE id = ?", (cid,)).fetchone()["priority_score"]
    assert stored == 1


@pytest.mark.parametrize("path", ["/complaints?sort=priority", "/complaints?sort_by=priority_score", "/complaints"])
def test_list_complaints_sorts_by_recomputed_priority_when_stale(path: str):
    three_days_ago = (datetime.now(timezone.utc) - timedelta(days=3, hours=2)).isoformat()
    now = datetime.now(timezone.utc).isoformat()
    with TestClient(app) as client:
        with get_connection() as conn:
            # Stale DB priority_score=1, but recomputed is high(5) + 1*2 + 3 = 10
            id_older = conn.execute(
                """INSERT INTO complaints
                   (category, description, language, lat, lng, landmark, landmark_en, urgency, created_at, confidence, report_count, verification_count, priority_score, status)
                   VALUES ('leaking_pipe', 'Older high', 'en', 13.0827, 80.2707, 'A', 'A', 'high', ?, 0.9, 1, 0, 1, 'submitted')""",
                (three_days_ago,),
            ).lastrowid
            # Higher DB priority_score=9, but recomputed is low(1) + 1*2 + 0 = 3
            id_newer = conn.execute(
                """INSERT INTO complaints
                   (category, description, language, lat, lng, landmark, landmark_en, urgency, created_at, confidence, report_count, verification_count, priority_score, status)
                   VALUES ('broken_tap', 'Newer low', 'en', 13.0927, 80.2707, 'B', 'B', 'low', ?, 0.9, 1, 0, 9, 'submitted')""",
                (now,),
            ).lastrowid

        listed = client.get(path)
        assert listed.status_code == 200
        ids = [item["id"] for item in listed.json()]
        assert ids == [id_older, id_newer]
