from __future__ import annotations

import re

import httpx
import pytest
from playwright.sync_api import expect

from helpers.db_inspect import count_rows, fetch_all
from helpers.ui import (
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


def _submit_without_edit(page) -> None:
    clicked: set[str] = set()
    for _ in range(4):
        confirm_btn = page.get_by_role("button", name=_CONFIRM_RE)
        did_click = False
        for idx in range(confirm_btn.count()):
            btn = confirm_btn.nth(idx)
            if not (btn.is_visible() and btn.is_enabled()):
                continue
            label = (btn.inner_text() or "").strip()
            if _EDIT_EXCLUDE_RE.search(label) or label in clicked:
                continue
            clicked.add(label)
            btn.click()
            page.wait_for_timeout(350)
            did_click = True
            break
        if not did_click:
            break


@pytest.mark.m3
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f9_01_backend_blocks_unconfirmed_low_confidence(
    backend_empty,
) -> None:
    handle, db_path = backend_empty
    with httpx.Client(base_url=handle.url, timeout=10.0) as client:
        res = client.post(
            "/complaints",
            json={
                "category": "leaking_pipe",
                "description": "Low confidence unconfirmed leak",
                "language": "en",
                "lat": 13.0827,
                "lng": 80.2707,
                "landmark": "Chennai Central",
                "landmark_en": "Chennai Central",
                "confidence": 0.59,
                "urgency": "medium",
                "confirmed": False,
            },
        )
    assert res.status_code == 400
    body = res.json()
    assert "detail" in body and str(body["detail"]).strip() != ""
    assert count_rows(db_path, "complaints") == 0


@pytest.mark.m3
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f9_02_ui_blocks_low_confidence_until_explicit_confirm(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    db_path = full_stack_empty["db_path"]
    page, errors, _ = page_with_errors

    post_requests: list[dict] = []
    nlp_responses: list[dict] = []

    def _on_request(req) -> None:
        if req.url.rstrip("/").endswith("/complaints") and req.method == "POST":
            try:
                data = req.post_data_json
            except Exception:
                data = None
            post_requests.append({"payload": data})

    def _on_response(res) -> None:
        if "/nlp/extract" in res.url and res.status == 200:
            try:
                nlp_responses.append(res.json())
            except Exception:
                pass

    page.on("request", _on_request)
    page.on("response", _on_response)

    goto_page(page, f"{fe.url}/report")
    select_language(page, "en")
    find_report_text_input(page).fill("water problem")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ):
        click_analyze_or_submit_text(page)

    assert len(nlp_responses) >= 1
    assert float(nlp_responses[-1]["confidence"]) < 0.6

    # Handle missing landmark prompt if shown before location step
    if "landmark" in (nlp_responses[-1].get("missing") or []):
        missing_input = page.locator("input[type='text'], textarea").last
        if missing_input.is_visible():
            missing_input.fill("Egmore")
            save_btn = page.get_by_role(
                "button", name=re.compile(r"save|continue|next|update|submit", re.IGNORECASE)
            ).first
            if save_btn.count() > 0 and save_btn.is_visible():
                save_btn.click()
                page.wait_for_timeout(300)

    advance_to_location_step(page)
    click_leaflet_map(page, 140, 140)
    page.wait_for_timeout(300)

    # Advance from location picker to read-back confirmation step
    cont_btn = page.get_by_role(
        "button", name=re.compile(r"continue|next|proceed", re.IGNORECASE)
    ).first
    if cont_btn.count() > 0 and cont_btn.is_visible() and cont_btn.is_enabled():
        cont_btn.click()
        page.wait_for_timeout(250)

    # Before clicking explicit read-back confirmation, POST /complaints must NOT have fired
    assert len(post_requests) == 0
    assert count_rows(db_path, "complaints") == 0

    # On confirmation step, submit button must remain disabled until low-confidence checkbox is checked
    submit_btn = page.get_by_role(
        "button", name=re.compile(r"yes,\s*submit|^\s*submit\s*$", re.IGNORECASE)
    ).first
    if submit_btn.count() > 0 and submit_btn.is_visible():
        assert not submit_btn.is_enabled(), "Submit button should remain disabled before low-confidence confirmation"

    # Low-confidence notice or explicit confirmation control should be visible before submit succeeds
    low_conf_confirm = page.locator("input[type='checkbox']").first
    expect(low_conf_confirm).to_be_visible(timeout=5000)
    if not low_conf_confirm.is_checked():
        low_conf_confirm.check()
        page.wait_for_timeout(200)

    _submit_without_edit(page)
    page.wait_for_timeout(600)

    assert len(post_requests) == 1
    assert post_requests[0]["payload"]["confirmed"] is True
    assert count_rows(db_path, "complaints") == 1
    assert errors == []


@pytest.mark.m3
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f9_03_geolocation_denied_falls_back_to_leaflet_tap(
    full_stack_empty: dict[str, object], pw_browser
) -> None:
    fe = full_stack_empty["frontend"]
    db_path = full_stack_empty["db_path"]
    context = pw_browser.new_context(
        viewport={"width": 1280, "height": 800},
        permissions=[],
    )
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    try:
        goto_page(page, f"{fe.url}/report")
        select_language(page, "en")
        find_report_text_input(page).fill("Broken tap near Mylapore tank")
        with page.expect_response(
            lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
        ):
            click_analyze_or_submit_text(page)
        advance_to_location_step(page)

        gps_btn = page.get_by_role(
            "button",
            name=re.compile(r"gps|location|current", re.IGNORECASE),
        ).first
        gps_btn.click()
        page.wait_for_timeout(600)
        expect(page.locator("body")).to_contain_text(
            re.compile(r"denied|unavailable|tap|map|permission|gps|failed|error", re.IGNORECASE),
            use_inner_text=True,
            timeout=5000,
        )

        # Recover cleanly by tapping the Leaflet map
        click_leaflet_map(page, 140, 140)
        page.wait_for_timeout(300)
        _submit_without_edit(page)
        page.wait_for_timeout(600)

        rows = fetch_all(db_path, "SELECT id, status FROM complaints")
        assert len(rows) == 1
        assert rows[0]["status"] == "submitted"
        assert errors == []
    finally:
        context.close()


@pytest.mark.m3
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f9_04_missing_location_prevents_post_complaints(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    db_path = full_stack_empty["db_path"]
    page, errors, _ = page_with_errors

    post_count = 0

    def _track_post(req) -> None:
        nonlocal post_count
        if req.url.rstrip("/").endswith("/complaints") and req.method == "POST":
            post_count += 1

    page.on("request", _track_post)
    goto_page(page, f"{fe.url}/report")
    select_language(page, "en")
    find_report_text_input(page).fill("Water pipe leaking near Adyar Depot")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ):
        click_analyze_or_submit_text(page)
    advance_to_location_step(page)

    # Deliberately skip GPS and skip Leaflet map click; attempt to proceed/submit
    _submit_without_edit(page)
    page.wait_for_timeout(500)

    assert post_count == 0, "POST /complaints must NOT be sent without coordinates"
    assert count_rows(db_path, "complaints") == 0
    expect(page.locator("body")).to_contain_text(
        re.compile(r"location|map|gps|tap|select|pin", re.IGNORECASE),
        use_inner_text=True,
        timeout=5000,
    )
    assert errors == []


@pytest.mark.m3
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f9_05_invalid_coordinates_and_enums_rejected_422(backend_empty) -> None:
    handle, db_path = backend_empty
    base = {
        "category": "leaking_pipe",
        "description": "Pipe leaking near Egmore",
        "language": "en",
        "lat": 13.0827,
        "lng": 80.2707,
        "landmark": "Egmore",
        "landmark_en": "Egmore",
        "confidence": 0.9,
        "urgency": "medium",
        "confirmed": True,
    }
    invalid_overrides = [
        {"lat": 95.0},
        {"lat": -95.0},
        {"lng": -185.0},
        {"lng": 185.0},
        {"category": "pothole"},
        {"language": "fr"},
        {"urgency": "critical"},
    ]
    with httpx.Client(base_url=handle.url, timeout=10.0) as client:
        for patch in invalid_overrides:
            res = client.post("/complaints", json={**base, **patch})
            assert res.status_code == 422, f"Expected 422 for {patch}, got {res.status_code}: {res.text}"
    assert count_rows(db_path, "complaints") == 0


@pytest.mark.m3
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f9_06_blank_whitespace_description_rejected_422(backend_empty) -> None:
    handle, db_path = backend_empty
    base = {
        "category": "broken_tap",
        "language": "en",
        "lat": 13.0827,
        "lng": 80.2707,
        "landmark": "Egmore",
        "landmark_en": "Egmore",
        "confidence": 0.9,
        "urgency": "medium",
        "confirmed": True,
    }
    with httpx.Client(base_url=handle.url, timeout=10.0) as client:
        for bad_desc in ("", "   ", "\t\n  "):
            res = client.post("/complaints", json={**base, "description": bad_desc})
            assert res.status_code == 422, f"Expected 422 for {bad_desc!r}, got {res.status_code}"
    assert count_rows(db_path, "complaints") == 0
