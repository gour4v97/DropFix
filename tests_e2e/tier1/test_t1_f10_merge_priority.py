from __future__ import annotations

import re

import httpx
import pytest
from playwright.sync_api import expect

from helpers.ui import (
    advance_to_location_step,
    click_analyze_or_submit_text,
    click_leaflet_map,
    find_report_text_input,
    goto_page,
    select_language,
)


@pytest.mark.m3
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f10_01_two_open_same_category_within_50m_merge(api_empty: httpx.Client) -> None:
    r1 = api_empty.post(
        "/complaints",
        json={
            "category": "leaking_pipe",
            "description": "Pipe leak near T Nagar",
            "language": "en",
            "lat": 13.0827,
            "lng": 80.2707,
            "landmark": "Chennai Central",
            "landmark_en": "Chennai Central",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
    )
    assert r1.status_code == 201
    cid = r1.json()["id"]

    r2 = api_empty.post(
        "/complaints",
        json={
            "category": "leaking_pipe",
            "description": "Same pipe leaking 40m away",
            "language": "en",
            "lat": 13.0830,
            "lng": 80.2709,
            "landmark": "Chennai Central",
            "landmark_en": "Chennai Central",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
    )
    assert r2.status_code == 200
    body2 = r2.json()
    assert body2["merged"] is True
    assert body2["id"] == cid
    assert body2["report_count"] == 2
    assert float(body2["priority_score"]) == pytest.approx(7.0, abs=0.01)

    listed = api_empty.get("/complaints")
    assert listed.status_code == 200
    assert len(listed.json()) == 1


@pytest.mark.m3
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f10_02_ui_displays_merged_with_existing_report_banner(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    seed_res = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "leaking_pipe",
            "description": "Existing open pipe leak at Chennai center",
            "language": "en",
            "lat": 13.0827,
            "lng": 80.2707,
            "landmark": "Central Station",
            "landmark_en": "Central Station",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
        timeout=5.0,
    )
    assert seed_res.status_code == 201
    existing_id = seed_res.json()["id"]

    goto_page(page, f"{fe.url}/report")
    select_language(page, "en")
    find_report_text_input(page).fill("Water pipe leaking near Central Station")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ):
        click_analyze_or_submit_text(page)
    advance_to_location_step(page)

    # Clicking center of Chennai-centered Leaflet map places marker within ~25m of [13.0827, 80.2707]
    map_el = page.locator(".leaflet-container").first
    map_el.wait_for(state="visible", timeout=10000)
    box = map_el.bounding_box()
    assert box is not None
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_timeout(300)

    clicked: set[str] = set()
    for _ in range(4):
        confirm_btn = page.get_by_role(
            "button", name=re.compile(r"yes|confirm|submit|continue|next", re.IGNORECASE)
        )
        did_click = False
        for idx in range(confirm_btn.count()):
            btn = confirm_btn.nth(idx)
            if not (btn.is_visible() and btn.is_enabled()):
                continue
            label = (btn.inner_text() or "").strip()
            if re.search(r"correct\s*it|edit|go\s*back|\bback\b", label, re.IGNORECASE) or label in clicked:
                continue
            clicked.add(label)
            btn.click()
            page.wait_for_timeout(350)
            did_click = True
            break
        if not did_click:
            break

    expect(page.locator("body")).to_contain_text(
        re.compile(r"merged with existing report", re.IGNORECASE), timeout=8000
    )
    body = page.locator("body").inner_text()
    assert "merged with existing report" in body.lower()
    assert str(existing_id) in body
    assert errors == []


@pytest.mark.m3
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f10_03_priority_score_formula_across_urgencies(api_empty: httpx.Client) -> None:
    cases = [
        ("low", 13.00, 80.20, 3.0),
        ("medium", 13.05, 80.25, 5.0),
        ("high", 13.10, 80.28, 7.0),
    ]
    for urgency, lat, lng, expected_score in cases:
        res = api_empty.post(
            "/complaints",
            json={
                "category": "other_water",
                "description": f"Water issue ({urgency})",
                "language": "en",
                "lat": lat,
                "lng": lng,
                "landmark": "Test Landmark",
                "landmark_en": "Test Landmark",
                "confidence": 0.9,
                "urgency": urgency,
                "confirmed": True,
            },
        )
        assert res.status_code == 201
        assert float(res.json()["priority_score"]) == pytest.approx(expected_score, abs=0.01)


@pytest.mark.m3
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f10_04_priority_score_recomputes_across_multiple_merges(
    api_empty: httpx.Client,
) -> None:
    base = {
        "category": "overflowing_tank",
        "description": "Tank overflowing",
        "language": "en",
        "lat": 13.0400,
        "lng": 80.2300,
        "landmark": "T Nagar",
        "landmark_en": "T Nagar",
        "confidence": 0.9,
        "urgency": "high",
        "confirmed": True,
    }
    r1 = api_empty.post("/complaints", json=base)
    assert r1.status_code == 201
    cid = r1.json()["id"]
    assert float(r1.json()["priority_score"]) == pytest.approx(7.0, abs=0.01)

    r2 = api_empty.post("/complaints", json={**base, "lat": 13.0402})
    assert r2.status_code == 200
    assert r2.json()["id"] == cid
    assert r2.json()["report_count"] == 2
    assert float(r2.json()["priority_score"]) == pytest.approx(9.0, abs=0.01)

    r3 = api_empty.post("/complaints", json={**base, "lat": 13.0401})
    assert r3.status_code == 200
    assert r3.json()["id"] == cid
    assert r3.json()["report_count"] == 3
    assert float(r3.json()["priority_score"]) == pytest.approx(11.0, abs=0.01)


@pytest.mark.m3
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f10_05_cross_language_open_same_category_within_100m_merge(
    api_empty: httpx.Client,
) -> None:
    r1 = api_empty.post(
        "/complaints",
        json={
            "category": "leaking_pipe",
            "description": "Pipe leaking near station",
            "language": "en",
            "lat": 13.0400,
            "lng": 80.2300,
            "landmark": "Station",
            "landmark_en": "Station",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
    )
    assert r1.status_code == 201
    cid = r1.json()["id"]

    r2 = api_empty.post(
        "/complaints",
        json={
            "category": "leaking_pipe",
            "description": "நிலையம் அருகே குழாய் கசிவு",
            "language": "ta",
            "lat": 13.0404,
            "lng": 80.2300,
            "landmark": "நிலையம்",
            "landmark_en": "Station",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
    )
    assert r2.status_code == 200
    assert r2.json()["merged"] is True
    assert r2.json()["id"] == cid
    assert r2.json()["report_count"] == 2
