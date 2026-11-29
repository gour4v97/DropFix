from __future__ import annotations

import re

import httpx
import pytest
from playwright.sync_api import expect

from helpers.ui import auth_headers, goto_page


@pytest.mark.m4
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f12_01_get_complaint_by_id_returns_full_schema_and_history(
    api_seeded: httpx.Client,
) -> None:
    res = api_seeded.get("/complaints/1")
    assert res.status_code == 200
    data = res.json()
    required_fields = {
        "id",
        "category",
        "description",
        "language",
        "lat",
        "lng",
        "landmark",
        "landmark_en",
        "created_at",
        "confidence",
        "report_count",
        "verification_count",
        "priority_score",
        "status",
        "status_history",
    }
    assert required_fields.issubset(data.keys())
    assert isinstance(data["status_history"], list)
    assert len(data["status_history"]) >= 1


@pytest.mark.m4
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f12_02_detail_page_renders_all_fields_and_report_count(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    base = {
        "category": "leaking_pipe",
        "description": "Major main leak at T. Nagar junction",
        "language": "en",
        "lat": 13.0418,
        "lng": 80.2341,
        "landmark": "T. Nagar",
        "landmark_en": "T. Nagar",
        "confidence": 0.85,
        "urgency": "high",
        "confirmed": True,
    }
    r1 = httpx.post(f"{be.url}/complaints", json=base, timeout=5.0)
    assert r1.status_code == 201
    cid = r1.json()["id"]
    httpx.post(f"{be.url}/complaints", json=base, timeout=5.0)
    httpx.post(f"{be.url}/complaints", json=base, timeout=5.0)

    goto_page(page, f"{fe.url}/complaint/{cid}")
    expect(page.locator("body")).to_contain_text("T. Nagar", timeout=8000)
    body = page.locator("body").inner_text()
    assert f"#{cid}" in body or str(cid) in body
    assert "T. Nagar" in body
    assert "Major main leak at T. Nagar junction" in body
    assert re.search(r"\b3\b", body)
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f12_03_detail_timeline_renders_chronological_status_history(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    created = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "broken_tap",
            "description": "Tap broken near Besant Nagar",
            "language": "en",
            "lat": 13.0003,
            "lng": 80.2667,
            "landmark": "Besant Nagar",
            "landmark_en": "Besant Nagar",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
        timeout=5.0,
    ).json()
    cid = created["id"]

    hdrs = auth_headers(be.url)
    for st, note in [
        ("verified", "Verified by citizens"),
        ("forwarded_simulated", "Simulated dispatch"),
        ("acknowledged", "Demo ack"),
    ]:
        patch = httpx.patch(
            f"{be.url}/complaints/{cid}/status",
            json={"status": st, "changed_by": "admin_1", "note": note},
            headers=hdrs,
            timeout=5.0,
        )
        assert patch.status_code == 200

    goto_page(page, f"{fe.url}/complaint/{cid}")
    expect(page.locator("body")).to_contain_text("Forwarded (simulated)", timeout=8000)
    body = page.locator("body").inner_text()
    assert "Verified by citizens" in body
    assert "Simulated dispatch" in body
    assert "Demo ack" in body
    assert "Forwarded (simulated)" in body
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f12_04_detail_displays_forwarded_simulated_badge(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    be = full_stack_seeded["backend"]
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors

    items = httpx.get(
        f"{be.url}/complaints", params={"status": "forwarded_simulated"}, timeout=5.0
    ).json()
    assert len(items) >= 1
    cid = items[0]["id"]

    goto_page(page, f"{fe.url}/complaint/{cid}")
    expect(page.locator("body")).to_contain_text("Forwarded (simulated)", timeout=8000)
    body = page.locator("body").inner_text()
    assert "Forwarded (simulated)" in body
    assert "forwarded to government" not in body.lower()
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f12_05_detail_deep_link_navigation_back_to_map(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors

    goto_page(page, f"{fe.url}/complaint/1")
    map_link = page.locator("a[href='/map']").first
    expect(map_link).to_be_visible(timeout=8000)
    map_link.click()
    expect(page).to_have_url(re.compile(r"/map/?$"), timeout=8000)
    assert errors == []
