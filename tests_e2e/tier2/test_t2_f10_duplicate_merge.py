from __future__ import annotations

from datetime import datetime, timedelta, timezone
import sqlite3

import httpx
import pytest
from helpers.ui import auth_headers

from helpers.db_inspect import haversine_meters


def _make_payload(
    *,
    category: str = "broken_tap",
    lat: float = 13.0827,
    lng: float = 80.2707,
    urgency: str = "medium",
    description: str = "Water issue near landmark",
) -> dict[str, object]:
    return {
        "category": category,
        "description": description,
        "language": "en",
        "lat": lat,
        "lng": lng,
        "landmark": "Chennai Test Point",
        "landmark_en": "Chennai Test Point",
        "confidence": 0.9,
        "urgency": urgency,
        "confirmed": True,
    }


@pytest.mark.m3
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f10_01_haversine_99m_inside_threshold_merges(api_empty: httpx.Client) -> None:
    lat1, lng1 = 13.0827, 80.2707
    lat2, lng2 = 13.08359, 80.2707
    dist = haversine_meters(lat1, lng1, lat2, lng2)
    assert 98.0 <= dist <= 100.0, f"Test coordinate drift: {dist}"

    r1 = api_empty.post("/complaints", json=_make_payload(lat=lat1, lng=lng1))
    assert r1.status_code == 201
    cid = r1.json()["id"]

    r2 = api_empty.post("/complaints", json=_make_payload(lat=lat2, lng=lng2))
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["merged"] is True
    assert b2["id"] == cid
    assert b2["report_count"] == 2


@pytest.mark.m3
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f10_02_haversine_101m_outside_threshold_does_not_merge(
    api_empty: httpx.Client,
) -> None:
    lat1, lng1 = 13.0827, 80.2707
    lat2, lng2 = 13.08361, 80.2707
    dist = haversine_meters(lat1, lng1, lat2, lng2)
    assert 100.0 < dist <= 102.5, f"Test coordinate drift: {dist}"

    r1 = api_empty.post("/complaints", json=_make_payload(lat=lat1, lng=lng1))
    assert r1.status_code == 201
    cid1 = r1.json()["id"]

    r2 = api_empty.post("/complaints", json=_make_payload(lat=lat2, lng=lng2))
    assert r2.status_code == 201
    b2 = r2.json()
    assert b2["merged"] is False
    assert b2["id"] != cid1
    assert b2["report_count"] == 1
    assert len(api_empty.get("/complaints").json()) == 2


@pytest.mark.m3
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f10_03_exact_zero_meters_and_99_9m_boundary_merge(
    api_empty: httpx.Client,
) -> None:
    lat1, lng1 = 13.0827, 80.2707
    lat_near_100 = 13.083598
    dist = haversine_meters(lat1, lng1, lat_near_100, lng1)
    assert 99.0 <= dist <= 100.0, f"Expected <=100.0m, got {dist}"

    r1 = api_empty.post("/complaints", json=_make_payload(category="leaking_pipe", lat=lat1, lng=lng1))
    assert r1.status_code == 201
    cid = r1.json()["id"]

    # Exact 0.0 m identical coordinates
    r2 = api_empty.post("/complaints", json=_make_payload(category="leaking_pipe", lat=lat1, lng=lng1))
    assert r2.status_code == 200
    assert r2.json()["merged"] is True
    assert r2.json()["id"] == cid
    assert r2.json()["report_count"] == 2

    # ~99.85 m boundary
    r3 = api_empty.post(
        "/complaints", json=_make_payload(category="leaking_pipe", lat=lat_near_100, lng=lng1)
    )
    assert r3.status_code == 200
    assert r3.json()["merged"] is True
    assert r3.json()["id"] == cid
    assert r3.json()["report_count"] == 3


@pytest.mark.m3
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f10_04_resolved_complaint_within_10m_does_not_merge(
    api_empty: httpx.Client,
) -> None:
    r1 = api_empty.post(
        "/complaints",
        json=_make_payload(category="leaking_pipe", lat=13.0827, lng=80.2707),
    )
    assert r1.status_code == 201
    cid1 = r1.json()["id"]

    patch = api_empty.patch(
        f"/complaints/{cid1}/status",
        json={"status": "resolved", "changed_by": "admin_1", "note": "Fixed"},
        headers=auth_headers(str(api_empty.base_url)),
    )
    assert patch.status_code == 200

    r2 = api_empty.post(
        "/complaints",
        json=_make_payload(category="leaking_pipe", lat=13.08275, lng=80.27075),
    )
    assert r2.status_code == 201
    assert r2.json()["merged"] is False
    assert r2.json()["id"] != cid1

    orig = api_empty.get(f"/complaints/{cid1}").json()
    assert orig["report_count"] == 1


@pytest.mark.m3
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f10_05_different_category_at_same_coords_does_not_merge(
    api_empty: httpx.Client,
) -> None:
    r1 = api_empty.post(
        "/complaints",
        json=_make_payload(category="leaking_pipe", lat=13.0827, lng=80.2707),
    )
    assert r1.status_code == 201
    cid1 = r1.json()["id"]

    r2 = api_empty.post(
        "/complaints",
        json=_make_payload(category="overflowing_tank", lat=13.0827, lng=80.2707),
    )
    assert r2.status_code == 201
    assert r2.json()["merged"] is False
    assert r2.json()["id"] != cid1

    items = api_empty.get("/complaints").json()
    assert len(items) == 2
    assert {c["category"] for c in items} == {"leaking_pipe", "overflowing_tank"}


@pytest.mark.m3
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f10_06_all_open_non_resolved_statuses_merge(api_empty: httpx.Client) -> None:
    targets = [
        ("verified", 13.0000, 80.2000),
        ("forwarded_simulated", 13.0500, 80.2500),
        ("acknowledged", 13.1000, 80.2900),
    ]
    for status, lat, lng in targets:
        r1 = api_empty.post(
            "/complaints",
            json=_make_payload(category="leaking_pipe", lat=lat, lng=lng, urgency="medium"),
        )
        assert r1.status_code == 201
        cid = r1.json()["id"]
        p = api_empty.patch(
            f"/complaints/{cid}/status",
            json={"status": status, "changed_by": "admin_1", "note": f"Moved to {status}"},
            headers=auth_headers(str(api_empty.base_url)),
        )
        assert p.status_code == 200

        r2 = api_empty.post(
            "/complaints",
            json=_make_payload(category="leaking_pipe", lat=lat + 0.0002, lng=lng, urgency="medium"),
        )
        assert r2.status_code == 200
        b2 = r2.json()
        assert b2["merged"] is True
        assert b2["id"] == cid
        assert b2["report_count"] == 2
        assert b2["status"] == status
        assert float(b2["priority_score"]) == pytest.approx(7.0, abs=0.01)


@pytest.mark.m3
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f10_07_multiple_candidates_selects_nearest_and_includes_days_open(
    backend_empty,
) -> None:
    handle, db_path = backend_empty
    lat_a, lng_a = 13.08270, 80.27070
    lat_b, lng_b = 13.08380, 80.27070  # ~122m from A (>100m, stays separate)
    lat_c, lng_c = 13.08305, 80.27070  # ~39m from A, ~83m from B

    assert haversine_meters(lat_a, lng_a, lat_b, lng_b) > 100.0
    assert haversine_meters(lat_a, lng_a, lat_c, lng_c) < haversine_meters(lat_b, lng_b, lat_c, lng_c)
    assert haversine_meters(lat_b, lng_b, lat_c, lng_c) <= 100.0

    with httpx.Client(base_url=handle.url, timeout=10.0) as client:
        r_a = client.post(
            "/complaints",
            json=_make_payload(category="leaking_pipe", lat=lat_a, lng=lng_a, urgency="low"),
        )
        assert r_a.status_code == 201
        id_a = r_a.json()["id"]

        r_b = client.post(
            "/complaints",
            json=_make_payload(category="leaking_pipe", lat=lat_b, lng=lng_b, urgency="low"),
        )
        assert r_b.status_code == 201
        id_b = r_b.json()["id"]
        assert id_b != id_a

        # Age Candidate A by 5 days in the isolated test DB
        old_ts = (datetime.now(timezone.utc) - timedelta(days=5, hours=1)).isoformat()
        with sqlite3.connect(db_path) as conn:
            conn.execute("UPDATE complaints SET created_at = ? WHERE id = ?", (old_ts, id_a))
            conn.commit()

        r_c = client.post(
            "/complaints",
            json=_make_payload(category="leaking_pipe", lat=lat_c, lng=lng_c, urgency="low"),
        )
        assert r_c.status_code == 200
        b_c = r_c.json()
        assert b_c["merged"] is True
        assert b_c["id"] == id_a, f"Expected nearest candidate A ({id_a}), got {b_c['id']}"
        assert b_c["report_count"] == 2
        # low(1) + report_count*2(4) + days_open(5) = 10.0
        assert float(b_c["priority_score"]) == pytest.approx(10.0, abs=0.01)

        b_state = client.get(f"/complaints/{id_b}").json()
        assert b_state["report_count"] == 1
