from __future__ import annotations

import re

import httpx
import pytest
from playwright.sync_api import expect

from helpers.db_inspect import fetch_all
from helpers.ui import (
    DEVANAGARI_RE,
    TAMIL_RE,
    advance_to_location_step,
    click_analyze_or_submit_text,
    click_leaflet_map,
    find_report_text_input,
    goto_page,
    select_language,
)

_CONFIRM_RE = re.compile(
    r"yes|confirm|correct|submit|continue|next|ஆம்|சரி|உறுதி|சமர்ப்பி|தொடர்|அடுத்து|हाँ|सही|जमा|दर्ज|आगे|अगला",
    re.IGNORECASE,
)
_EDIT_EXCLUDE_RE = re.compile(
    r"correct\s*it|edit|change|go\s*back|\bback\b|திருத்த|திரும்பு|மாற்ற|सुधार|वापस",
    re.IGNORECASE,
)


def _confirm_and_submit_if_two_step(page) -> None:
    clicked: set[str] = set()
    for _ in range(4):
        confirm_btn = page.get_by_role("button", name=_CONFIRM_RE)
        did_click = False
        for idx in range(confirm_btn.count()):
            btn = confirm_btn.nth(idx)
            if not (btn.is_visible() and btn.is_enabled()):
                continue
            label = (btn.inner_text() or "").strip()
            if _EDIT_EXCLUDE_RE.search(label):
                continue
            if label in clicked:
                continue
            clicked.add(label)
            btn.click()
            page.wait_for_timeout(350)
            did_click = True
            break
        if not did_click:
            break


@pytest.mark.m3
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f9_01_complete_english_guided_report_via_map_tap(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    db_path = full_stack_empty["db_path"]
    page, errors, _ = page_with_errors
    created_payloads: list[dict] = []

    def _on_response(r) -> None:
        if r.url.rstrip("/").endswith("/complaints") and r.request.method == "POST":
            try:
                body = r.json()
            except Exception:
                body = None
            created_payloads.append({"status": r.status, "body": body})

    page.on("response", _on_response)

    goto_page(page, f"{fe.url}/report")
    select_language(page, "en")
    find_report_text_input(page).fill("Burst water pipe near Adyar Signal causing heavy leak")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ):
        click_analyze_or_submit_text(page)
    advance_to_location_step(page)

    click_leaflet_map(page, 140, 140)
    page.wait_for_timeout(300)
    _confirm_and_submit_if_two_step(page)
    page.wait_for_timeout(600)

    assert len(created_payloads) >= 1, "Expected POST /complaints request"
    post_res = created_payloads[-1]
    assert post_res["status"] == 201
    assert isinstance(post_res["body"], dict), f"Non-JSON response body: {post_res}"
    cid = post_res["body"]["id"]
    assert post_res["body"]["merged"] is False
    assert post_res["body"]["status"] == "submitted"

    expect(page.locator("body")).to_contain_text(str(cid), timeout=5000)
    detail_link = page.locator(f"a[href*='/complaint/{cid}']").first
    if detail_link.count() > 0:
        detail_link.click()
        page.wait_for_timeout(300)
        assert f"/complaint/{cid}" in page.url

    rows = fetch_all(db_path, "SELECT * FROM complaints WHERE id = ?", (cid,))
    assert len(rows) == 1 and rows[0]["status"] == "submitted"
    assert errors == []


@pytest.mark.m3
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f9_02_tamil_guided_report_with_missing_landmark_followup(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    db_path = full_stack_empty["db_path"]
    page, errors, _ = page_with_errors

    goto_page(page, f"{fe.url}/report")
    select_language(page, "ta")
    find_report_text_input(page).fill("குழாய் உடைந்து தண்ணீர் ஒழுகுகிறது")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ):
        click_analyze_or_submit_text(page)
    expect(page.locator("body")).to_contain_text(TAMIL_RE, timeout=5000)

    # Answer missing-landmark prompt
    missing_input = page.locator("input[type='text'], textarea").last
    missing_input.fill("மயிலாப்பூர்")
    continue_btn = page.get_by_role(
        "button", name=re.compile(r"save|continue|next|update|submit|சேமி|தொடர்|அடுத்து", re.IGNORECASE)
    ).first
    if continue_btn.count() > 0 and continue_btn.is_visible():
        continue_btn.click()
        page.wait_for_timeout(300)

    advance_to_location_step(page)
    click_leaflet_map(page, 130, 130)
    page.wait_for_timeout(300)
    _confirm_and_submit_if_two_step(page)
    page.wait_for_timeout(600)

    rows = fetch_all(db_path, "SELECT language, landmark, status FROM complaints")
    assert len(rows) == 1
    assert rows[0]["language"] == "ta"
    assert "மயிலாப்பூர்" in rows[0]["landmark"]
    assert rows[0]["status"] == "submitted"
    assert errors == []


@pytest.mark.m3
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f9_03_hindi_guided_report_via_gps_geolocation(
    full_stack_empty: dict[str, object], pw_browser
) -> None:
    fe = full_stack_empty["frontend"]
    db_path = full_stack_empty["db_path"]
    context = pw_browser.new_context(
        viewport={"width": 1280, "height": 800},
        geolocation={"latitude": 13.0418, "longitude": 80.2341},
        permissions=["geolocation"],
    )
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        goto_page(page, f"{fe.url}/report")
        select_language(page, "hi")
        find_report_text_input(page).fill("टी नगर के पास पानी की टंकी ओवरफ्लो हो रही है")
        with page.expect_response(
            lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
        ):
            click_analyze_or_submit_text(page)
        advance_to_location_step(page)

        gps_btn = page.get_by_role(
            "button",
            name=re.compile(r"gps|location|current|இடம்|लोकेशन|स्थान", re.IGNORECASE),
        ).first
        gps_btn.click()
        page.wait_for_timeout(500)
        expect(page.locator("body")).to_contain_text(DEVANAGARI_RE, timeout=5000)

        _confirm_and_submit_if_two_step(page)
        page.wait_for_timeout(600)

        rows = fetch_all(db_path, "SELECT language, category, lat, lng, status FROM complaints")
        assert len(rows) == 1
        assert rows[0]["language"] == "hi"
        assert rows[0]["category"] == "overflowing_tank"
        assert float(rows[0]["lat"]) == pytest.approx(13.0418, abs=0.01)
        assert float(rows[0]["lng"]) == pytest.approx(80.2341, abs=0.01)
        assert rows[0]["status"] == "submitted"
        assert errors == []
    finally:
        context.close()


@pytest.mark.m3
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f9_04_post_complaints_creates_submitted_row_and_status_history(
    api_empty: httpx.Client,
) -> None:
    payload = {
        "category": "broken_tap",
        "description": "Tap broken at Marina bus stop",
        "language": "en",
        "lat": 13.0500,
        "lng": 80.2824,
        "landmark": "Marina Bus Stop",
        "landmark_en": "Marina Bus Stop",
        "confidence": 0.9,
        "urgency": "medium",
        "confirmed": True,
    }
    res = api_empty.post("/complaints", json=payload)
    assert res.status_code == 201
    body = res.json()
    assert body["merged"] is False
    cid = body["id"]
    assert isinstance(cid, int)
    assert body["status"] == "submitted"
    assert body["report_count"] == 1
    assert body["verification_count"] == 0
    assert float(body["priority_score"]) == pytest.approx(5.0, abs=0.01)

    detail = api_empty.get(f"/complaints/{cid}")
    assert detail.status_code == 200
    history = detail.json()["status_history"]
    assert len(history) == 1
    assert history[0]["status"] == "submitted"


@pytest.mark.m3
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f9_05_correct_it_flow_edits_details_before_submit(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    db_path = full_stack_empty["db_path"]
    page, errors, _ = page_with_errors
    post_count = 0

    def _track_post(req):
        nonlocal post_count
        if req.url.rstrip("/").endswith("/complaints") and req.method == "POST":
            post_count += 1

    page.on("request", _track_post)
    goto_page(page, f"{fe.url}/report")
    select_language(page, "en")
    find_report_text_input(page).fill("Broken tap near Anna Park")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ):
        click_analyze_or_submit_text(page)
    advance_to_location_step(page)

    click_leaflet_map(page, 140, 140)
    page.wait_for_timeout(200)

    edit_btn = page.get_by_role(
        "button",
        name=re.compile(
            r"correct\s*it|edit|change|go\s*back|\bback\b|திருத்த|திரும்பு|மாற்ற|सुधार|वापस",
            re.IGNORECASE,
        ),
    ).first
    if edit_btn.count() == 0 or not edit_btn.is_visible():
        loc_continue = page.get_by_role(
            "button",
            name=re.compile(r"continue|next|proceed|தொடர்|அடுத்து|आगे|अगला", re.IGNORECASE),
        ).first
        if loc_continue.count() > 0 and loc_continue.is_visible() and loc_continue.is_enabled():
            loc_continue.click()
            expect(edit_btn).to_be_visible(timeout=5000)
    edit_btn.click()
    page.wait_for_timeout(250)
    assert post_count == 0, "Clicking 'Correct it' must NOT submit POST /complaints"

    # Modify category or landmark/description in edit controls and assert persistence
    edited_kind: str | None = None
    cat_select = page.locator("select").first
    if cat_select.count() > 0 and cat_select.is_visible():
        cat_select.select_option("leaking_pipe")
        edited_kind = "category"
    else:
        cat_btn = page.get_by_role("button", name=re.compile(r"leaking\s*pipe", re.IGNORECASE)).first
        if cat_btn.count() > 0 and cat_btn.is_visible():
            cat_btn.click()
            edited_kind = "category"
        else:
            edit_inp = find_report_text_input(page)
            if edit_inp.count() > 0 and edit_inp.is_visible():
                edit_inp.fill("Burst water pipe near Edited Anna Park")
                edited_kind = "text"
                with page.expect_response(
                    lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
                ):
                    click_analyze_or_submit_text(page)
                advance_to_location_step(page)
                click_leaflet_map(page, 140, 140)
                page.wait_for_timeout(200)

    assert edited_kind is not None, "Expected editable category or text field after clicking Correct it"
    save_btn = page.get_by_role(
        "button", name=re.compile(r"save|update|apply|சேமி|सहेज", re.IGNORECASE)
    ).first
    if save_btn.count() > 0 and save_btn.is_visible() and save_btn.is_enabled():
        save_btn.click()
        page.wait_for_timeout(300)

    _confirm_and_submit_if_two_step(page)
    page.wait_for_timeout(600)

    rows = fetch_all(db_path, "SELECT category, description, landmark FROM complaints")
    assert len(rows) == 1
    if edited_kind == "category":
        assert rows[0]["category"] == "leaking_pipe", f"Expected edited category leaking_pipe, got {rows[0]}"
    else:
        assert "Edited Anna Park" in f"{rows[0]['description']} {rows[0]['landmark']}"
    assert post_count == 1
    assert errors == []


@pytest.mark.m3
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f9_06_confidence_060_boundary_allows_submission(api_empty: httpx.Client) -> None:
    res = api_empty.post(
        "/complaints",
        json={
            "category": "leaking_pipe",
            "description": "Pipe leak at boundary confidence",
            "language": "en",
            "lat": 13.0827,
            "lng": 80.2707,
            "landmark": "Egmore",
            "landmark_en": "Egmore",
            "confidence": 0.60,
            "urgency": "medium",
            "confirmed": True,
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert float(body["confidence"]) == pytest.approx(0.60, abs=1e-6)
    assert body["status"] == "submitted"
