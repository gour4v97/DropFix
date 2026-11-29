from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess

import httpx
import pytest
from playwright.sync_api import expect

from helpers.db_inspect import (
    CATEGORIES,
    STATUSES,
    compute_priority_score,
    count_rows,
    fetch_all,
)
from helpers.servers import FRONTEND_DIR, LIVE_DB_PATH, REPO_ROOT, run_seed, snapshot_file_state, start_backend
from helpers.ui import (
    DEVANAGARI_RE,
    TAMIL_RE,
    advance_to_location_step,
    click_analyze_or_submit_text,
    click_leaflet_map,
    login_browser,
    click_mic_button,
    find_report_text_input,
    goto_page,
    select_language,
    wait_for_leaflet_ready,
)

_CONFIRM_RE = re.compile(
    r"yes|confirm|submit|continue|next|ஆம்|சரி|உறுதி|சமர்ப்பி|தொடர்|அடுத்து|हाँ|सही|जमा|दर्ज|आगे|अगला",
    re.IGNORECASE,
)
_EDIT_EXCLUDE_RE = re.compile(
    r"correct\s*it|edit|change|go\s*back|\bback\b|திருத்த|திரும்பு|மாற்ற|सुधार|वापस",
    re.IGNORECASE,
)


def _advance_location_to_confirm(page) -> None:
    cont_btn = page.get_by_role(
        "button",
        name=re.compile(r"continue|next|proceed|தொடர்|அடுத்து|आगे|अगला", re.IGNORECASE),
    ).first
    if cont_btn.count() > 0 and cont_btn.is_visible() and cont_btn.is_enabled():
        cont_btn.click()
        page.wait_for_timeout(250)


def _confirm_and_submit(page) -> None:
    clicked: set[str] = set()
    for _ in range(6):
        chk = page.locator("input[type='checkbox']").first
        if chk.count() > 0 and chk.is_visible() and not chk.is_checked():
            chk.check()
            page.wait_for_timeout(150)
        confirm_btns = page.get_by_role("button", name=_CONFIRM_RE)
        did_click = False
        for idx in range(confirm_btns.count()):
            btn = confirm_btns.nth(idx)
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


def _fill_missing_landmark_if_prompted(page, landmark_text: str) -> None:
    page.wait_for_timeout(300)
    map_el = page.locator(".leaflet-container").first
    if map_el.count() > 0 and map_el.is_visible():
        return
    missing_inp = page.locator("input[type='text'], textarea").last
    if missing_inp.count() > 0 and missing_inp.is_visible() and missing_inp.is_enabled():
        missing_inp.fill(landmark_text)
        save_btn = page.get_by_role(
            "button",
            name=re.compile(
                r"save|continue|next|update|submit|confirm|சேமி|தொடர்|அடுத்து|सहेज|आगे|अगला",
                re.IGNORECASE,
            ),
        ).first
        if save_btn.count() > 0 and save_btn.is_visible() and save_btn.is_enabled():
            save_btn.click()
            page.wait_for_timeout(300)


def _click_map_center(page) -> None:
    map_el = page.locator(".leaflet-container").first
    map_el.wait_for(state="visible", timeout=10000)
    box = map_el.bounding_box()
    assert box is not None and box["width"] > 50 and box["height"] > 50
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_timeout(300)


def _select_demo_user(page, user_id: str) -> None:
    user_select = page.locator("select").filter(has_text=user_id).first
    if user_select.count() > 0:
        user_select.select_option(user_id)
        page.wait_for_timeout(200)
        return
    btn_pattern = (
        re.compile(r"\badmin_1\b|enter\s*admin|admin\s*login", re.IGNORECASE)
        if user_id == "admin_1"
        else re.compile(rf"\b{re.escape(user_id)}\b", re.IGNORECASE)
    )
    user_btn = page.get_by_role("button", name=btn_pattern).first
    expect(user_btn).to_be_visible(timeout=5000)
    user_btn.click()
    page.wait_for_timeout(200)


def _apply_filter(page, option_value: str, fallback_text_re: re.Pattern[str]) -> None:
    sel = page.locator("select").filter(
        has_text=re.compile(fallback_text_re.pattern.replace(r"\b", ""), re.IGNORECASE)
    ).first
    if sel.count() > 0:
        sel.select_option(option_value)
        return
    btn = page.get_by_role("button", name=fallback_text_re).first
    expect(btn).to_be_visible(timeout=5000)
    btn.click()


def _marker_locator(page):
    return page.locator(".leaflet-marker-icon, path.leaflet-interactive")


def _transition_admin_row_status(page, be_url: str, cid: int, target_status: str) -> None:
    row = page.locator("table tbody tr").filter(
        has_text=re.compile(rf"(?:DF-|\b){cid}(?!\d)", re.IGNORECASE)
    ).first
    expect(row).to_be_visible(timeout=8000)
    row_select = row.locator("select").first
    if row_select.count() > 0 and row_select.is_visible():
        row_select.select_option(target_status)
        with page.expect_response(
            lambda r: f"/complaints/{cid}/status" in r.url and r.status == 200,
            timeout=8000,
        ):
            row.locator("button").first.click()
        return
    btn_re_map = {
        "verified": re.compile(r"\bverify\b|\bverified\b", re.IGNORECASE),
        "forwarded_simulated": re.compile(r"forward", re.IGNORECASE),
        "acknowledged": re.compile(r"acknowledg", re.IGNORECASE),
        "resolved": re.compile(r"resolv", re.IGNORECASE),
    }
    btn = row.get_by_role("button", name=btn_re_map[target_status]).first
    expect(btn).to_be_visible(timeout=5000)
    with page.expect_response(
        lambda r: f"/complaints/{cid}/status" in r.url and r.status == 200,
        timeout=8000,
    ):
        btn.click()


@pytest.mark.tier3
@pytest.mark.m1
@pytest.mark.browser
@pytest.mark.api
def test_t3_01_skeleton_health_landing_cors_and_live_count(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    be = full_stack_seeded["backend"]
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors

    health_res = httpx.get(
        f"{be.url}/health",
        headers={"Origin": "http://localhost:5173"},
        timeout=5.0,
    )
    assert health_res.status_code == 200
    assert health_res.headers.get("access-control-allow-origin") in {
        "http://localhost:5173",
        "*",
    }
    hdata = health_res.json()
    assert hdata["status"] == "ok"
    assert hdata["database"] == "ok"
    assert hdata["complaints_count"] == 20

    health_statuses: list[int] = []
    page.on(
        "response",
        lambda r: health_statuses.append(r.status)
        if r.url.rstrip("/").endswith("/health")
        else None,
    )
    goto_page(page, f"{fe.url}/")
    expect(page.locator("body")).to_contain_text(
        re.compile(r"\bok\b|healthy", re.IGNORECASE),
        use_inner_text=True,
        timeout=8000,
    )
    expect(page.locator("body")).to_contain_text(
        re.compile(r"\b20\b"),
        use_inner_text=True,
        timeout=8000,
    )
    assert 200 in health_statuses
    assert errors == []


@pytest.mark.tier3
@pytest.mark.m1
@pytest.mark.m4
@pytest.mark.browser
@pytest.mark.api
def test_t3_02_seed_to_public_map_all_20_chennai_pins(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    be = full_stack_seeded["backend"]
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors

    rows = httpx.get(f"{be.url}/complaints", timeout=5.0).json()
    assert len(rows) == 20
    assert {r["category"] for r in rows} == CATEGORIES
    assert {r["status"] for r in rows} == STATUSES
    for r in rows:
        assert 12.85 <= float(r["lat"]) <= 13.25
        assert 80.05 <= float(r["lng"]) <= 80.35

    goto_page(page, f"{fe.url}/map")
    wait_for_leaflet_ready(page)
    expect(_marker_locator(page)).to_have_count(20, timeout=8000)

    expected_leaks = sum(1 for r in rows if r["category"] == "leaking_pipe")
    _apply_filter(page, "leaking_pipe", re.compile(r"leaking|pipe", re.IGNORECASE))
    expect(_marker_locator(page)).to_have_count(expected_leaks, timeout=8000)
    assert errors == []


@pytest.mark.tier3
@pytest.mark.m1
@pytest.mark.m5
@pytest.mark.browser
def test_t3_03_seed_to_admin_dashboard_kpis_and_recharts(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    be = full_stack_seeded["backend"]
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors

    rows = httpx.get(f"{be.url}/complaints", timeout=5.0).json()
    assert len(rows) == 20
    status_counts = {st: sum(1 for r in rows if r["status"] == st) for st in STATUSES}
    assert sum(status_counts.values()) == 20

    goto_page(page, f"{fe.url}/admin")
    login_browser(page, be.url)
    _select_demo_user(page, "admin_1")
    expect(page.locator("body")).to_contain_text("20", use_inner_text=True, timeout=8000)
    body = page.locator("body").inner_text()
    for label in ("Submitted", "Verified", "Forwarded (simulated)", "Acknowledged", "Resolved"):
        assert re.search(re.escape(label), body, re.IGNORECASE), f"Missing KPI label '{label}'"
    for cnt in status_counts.values():
        assert re.search(rf"\b{cnt}\b", body), f"Expected KPI count {cnt} in admin body"

    wrappers = page.locator(".recharts-wrapper")
    expect(wrappers.nth(1)).to_be_visible(timeout=8000)
    assert wrappers.count() >= 2
    for idx in range(2):
        box = wrappers.nth(idx).bounding_box()
        assert box is not None and box["width"] > 50 and box["height"] > 50
    assert errors == []


@pytest.mark.tier3
@pytest.mark.m1
@pytest.mark.m2
@pytest.mark.m3
@pytest.mark.browser
def test_t3_04_i18n_langs_toggle_during_report_guided_flow(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    langs_src = (FRONTEND_DIR / "src" / "i18n" / "langs.ts").read_text(encoding="utf-8")
    assert '"en-IN"' in langs_src and '"ta-IN"' in langs_src and '"hi-IN"' in langs_src
    bundles = {
        code: json.loads((FRONTEND_DIR / "src" / "i18n" / f"{code}.json").read_text(encoding="utf-8"))
        for code in ("en", "ta", "hi")
    }
    assert set(bundles["en"].keys()) == set(bundles["ta"].keys()) == set(bundles["hi"].keys())

    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/report")

    select_language(page, "en")
    expect(page.locator("main")).to_contain_text(
        re.compile(r"report|speak|water|pipe", re.IGNORECASE),
        use_inner_text=True,
        timeout=5000,
    )
    select_language(page, "hi")
    expect(page.locator("main")).to_contain_text(DEVANAGARI_RE, use_inner_text=True, timeout=5000)
    select_language(page, "ta")
    expect(page.locator("main")).to_contain_text(TAMIL_RE, use_inner_text=True, timeout=5000)

    find_report_text_input(page).fill("குழாய் உடைந்து தண்ணீர் ஒழுகுகிறது")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ):
        click_analyze_or_submit_text(page)
    expect(page.locator("body")).to_contain_text(TAMIL_RE, use_inner_text=True, timeout=5000)
    _fill_missing_landmark_if_prompted(page, "மயிலாப்பூர்")

    advance_to_location_step(page)
    _click_map_center(page)
    _advance_location_to_confirm(page)
    expect(page.locator("body")).to_contain_text("மயிலாப்பூர்", use_inner_text=True, timeout=5000)

    # Toggle to Hindi mid-flow / read-back and verify dynamic localization without unresolved placeholders
    select_language(page, "hi")
    expect(page.locator("main")).to_contain_text(DEVANAGARI_RE, use_inner_text=True, timeout=5000)
    body = page.locator("body").inner_text()
    assert "{{" not in body and "}}" not in body
    assert errors == []


@pytest.mark.tier3
@pytest.mark.m2
@pytest.mark.m3
@pytest.mark.browser
def test_t3_05_usespeech_and_usetts_degrade_gracefully_in_tamil_report(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    db_path = full_stack_empty["db_path"]
    page, errors, context = page_with_errors

    # Capability boundary shim ONLY for Web Speech browser APIs; backend HTTP remains 100% real.
    context.add_init_script(
        """
        window.SpeechRecognition = undefined;
        window.webkitSpeechRecognition = undefined;
        if (window.speechSynthesis) {
            window.speechSynthesis.getVoices = () => [];
        }
        """
    )

    goto_page(page, f"{fe.url}/report")
    select_language(page, "ta")
    expect(page.locator("main")).to_contain_text(TAMIL_RE, use_inner_text=True, timeout=5000)

    inp = find_report_text_input(page)
    expect(inp).to_be_visible()
    expect(inp).to_be_enabled()
    inp.fill("குழாய் உடைந்து தண்ணீர் ஒழுகுகிறது")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ):
        click_analyze_or_submit_text(page)

    expect(page.locator("body")).to_contain_text(TAMIL_RE, use_inner_text=True, timeout=5000)
    _fill_missing_landmark_if_prompted(page, "அடையாறு")
    advance_to_location_step(page)
    _click_map_center(page)

    with page.expect_response(
        lambda r: r.url.rstrip("/").endswith("/complaints") and r.request.method == "POST",
        timeout=8000,
    ) as post_info:
        _confirm_and_submit(page)
    assert post_info.value.status == 201
    cid = post_info.value.json()["id"]

    expect(page.locator("body")).to_contain_text(str(cid), use_inner_text=True, timeout=5000)
    expect(page.locator("body")).to_contain_text(TAMIL_RE, use_inner_text=True, timeout=5000)
    assert count_rows(db_path, "complaints") == 1
    assert errors == []


@pytest.mark.tier3
@pytest.mark.m2
@pytest.mark.m3
@pytest.mark.browser
def test_t3_06_nlp_extract_missing_landmark_single_prompt_to_complaint(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    db_path = full_stack_empty["db_path"]
    page, errors, _ = page_with_errors

    goto_page(page, f"{fe.url}/report")
    select_language(page, "en")
    find_report_text_input(page).fill("Water pipe is leaking badly since morning")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ) as nlp_info:
        click_analyze_or_submit_text(page)

    nlp_json = nlp_info.value.json()
    assert nlp_json["category"] == "leaking_pipe"
    assert nlp_json["landmark"] == ""
    assert nlp_json["landmark_en"] == ""
    assert "landmark" in nlp_json["missing"]

    expect(page.locator("body")).to_contain_text(
        re.compile(r"landmark|where|location|near", re.IGNORECASE),
        use_inner_text=True,
        timeout=5000,
    )
    _fill_missing_landmark_if_prompted(page, "Adyar Depot")
    advance_to_location_step(page)
    _click_map_center(page)
    _advance_location_to_confirm(page)

    expect(page.locator("body")).to_contain_text("Adyar Depot", use_inner_text=True, timeout=5000)
    with page.expect_response(
        lambda r: r.url.rstrip("/").endswith("/complaints") and r.request.method == "POST",
        timeout=8000,
    ) as post_info:
        _confirm_and_submit(page)
    assert post_info.value.status == 201
    req_body = post_info.value.request.post_data_json
    assert "Adyar Depot" in f"{req_body.get('landmark', '')} {req_body.get('landmark_en', '')}"

    rows = fetch_all(db_path, "SELECT category, landmark, status FROM complaints")
    assert len(rows) == 1
    assert rows[0]["category"] == "leaking_pipe"
    assert "Adyar Depot" in rows[0]["landmark"]
    assert rows[0]["status"] == "submitted"
    assert errors == []


@pytest.mark.tier3
@pytest.mark.m2
@pytest.mark.m3
@pytest.mark.browser
@pytest.mark.api
def test_t3_07_nlp_low_confidence_guard_ui_and_api_400(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    db_path = full_stack_empty["db_path"]
    page, errors, _ = page_with_errors

    bad_res = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "other_water",
            "description": "Ambiguous low confidence water issue",
            "language": "en",
            "lat": 13.0827,
            "lng": 80.2707,
            "landmark": "Egmore",
            "landmark_en": "Egmore",
            "confidence": 0.55,
            "urgency": "low",
            "confirmed": False,
        },
        timeout=5.0,
    )
    assert bad_res.status_code == 400
    assert count_rows(db_path, "complaints") == 0

    post_requests: list[dict] = []

    def _on_post(req) -> None:
        if req.url.rstrip("/").endswith("/complaints") and req.method == "POST":
            post_requests.append(req.post_data_json or {})

    page.on("request", _on_post)
    goto_page(page, f"{fe.url}/report")
    select_language(page, "en")
    find_report_text_input(page).fill("water problem")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ) as nlp_info:
        click_analyze_or_submit_text(page)

    nlp_data = nlp_info.value.json()
    assert float(nlp_data["confidence"]) < 0.6
    if "landmark" in nlp_data.get("missing", []):
        _fill_missing_landmark_if_prompted(page, "Egmore")

    advance_to_location_step(page)
    _click_map_center(page)
    _advance_location_to_confirm(page)
    page.wait_for_timeout(300)
    assert post_requests == [], "Low-confidence report must NOT auto-submit without explicit confirmation"

    # On confirm step before checking low-confidence confirmation, submit button must be disabled
    submit_only = page.get_by_role("button", name=re.compile(r"yes,\s*submit|^submit", re.IGNORECASE)).first
    confirm_chk = page.locator("input[type='checkbox']").first
    expect(confirm_chk).to_be_visible(timeout=5000)
    if submit_only.count() > 0 and submit_only.is_visible():
        assert not submit_only.is_enabled(), "Submit should remain disabled until low-confidence confirmation"
    confirm_chk.check()

    with page.expect_response(
        lambda r: r.url.rstrip("/").endswith("/complaints") and r.request.method == "POST",
        timeout=8000,
    ) as post_info:
        _confirm_and_submit(page)
    assert post_info.value.status == 201
    assert post_requests[-1].get("confirmed") is True
    assert count_rows(db_path, "complaints") == 1
    assert errors == []


@pytest.mark.tier3
@pytest.mark.m2
@pytest.mark.m3
@pytest.mark.browser
def test_t3_08_multilingual_nlp_and_100m_duplicate_merge(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    db_path = full_stack_empty["db_path"]
    page, errors, _ = page_with_errors

    goto_page(page, f"{fe.url}/report")
    select_language(page, "en")
    find_report_text_input(page).fill("Burst water pipe near Velachery bus stand")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ) as nlp1:
        click_analyze_or_submit_text(page)
    assert nlp1.value.json()["category"] == "leaking_pipe"

    advance_to_location_step(page)
    _click_map_center(page)
    with page.expect_response(
        lambda r: r.url.rstrip("/").endswith("/complaints") and r.request.method == "POST",
        timeout=8000,
    ) as post1:
        _confirm_and_submit(page)
    assert post1.value.status == 201
    first_body = post1.value.json()
    cid = first_body["id"]
    base_score = float(first_body["priority_score"])

    goto_page(page, f"{fe.url}/report")
    select_language(page, "ta")
    find_report_text_input(page).fill("Velachery bus stand kitta pipe udainju thanni poguthu")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ) as nlp2:
        click_analyze_or_submit_text(page)
    assert nlp2.value.json()["category"] == "leaking_pipe"

    advance_to_location_step(page)
    _click_map_center(page)
    with page.expect_response(
        lambda r: r.url.rstrip("/").endswith("/complaints") and r.request.method == "POST",
        timeout=8000,
    ) as post2:
        _confirm_and_submit(page)
    assert post2.value.status == 200
    merged_body = post2.value.json()
    assert merged_body["merged"] is True
    assert merged_body["id"] == cid
    assert merged_body["report_count"] == 2
    assert float(merged_body["priority_score"]) == pytest.approx(base_score + 2.0, abs=0.01)

    expect(page.locator("body")).to_contain_text(
        re.compile(
            r"merged with existing report|ஏற்கனவே உள்ள புகார்.*இணைக்கப்பட்டது",
            re.IGNORECASE,
        ),
        use_inner_text=True,
        timeout=8000,
    )
    expect(page.locator("body")).to_contain_text(str(cid), use_inner_text=True, timeout=5000)
    assert count_rows(db_path, "complaints") == 1
    assert errors == []


@pytest.mark.tier3
@pytest.mark.m3
@pytest.mark.m4
@pytest.mark.browser
def test_t3_09_guided_report_to_map_popup_to_detail(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    goto_page(page, f"{fe.url}/report")
    select_language(page, "en")
    find_report_text_input(page).fill("Public tap broken near Marina Lighthouse")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ):
        click_analyze_or_submit_text(page)
    advance_to_location_step(page)
    click_leaflet_map(page, 140, 140)
    page.wait_for_timeout(300)

    with page.expect_response(
        lambda r: r.url.rstrip("/").endswith("/complaints") and r.request.method == "POST",
        timeout=8000,
    ) as post_info:
        _confirm_and_submit(page)
    assert post_info.value.status == 201
    cid = post_info.value.json()["id"]

    goto_page(page, f"{fe.url}/map")
    wait_for_leaflet_ready(page)
    expect(_marker_locator(page)).to_have_count(1, timeout=8000)
    _marker_locator(page).first.click(force=True)

    popup = page.locator(".leaflet-popup-content").first
    popup.wait_for(state="visible", timeout=5000)
    link = popup.locator(f"a[href*='/complaint/{cid}']").first
    expect(link).to_be_visible(timeout=5000)
    link.click()

    expect(page).to_have_url(re.compile(rf"/complaint/{cid}/?$"), timeout=8000)
    expect(page.locator("body")).to_contain_text("Marina", use_inner_text=True, timeout=5000)
    body = page.locator("body").inner_text()
    assert str(cid) in body
    assert re.search(r"submitted", body, re.IGNORECASE)
    assert errors == []


@pytest.mark.tier3
@pytest.mark.m3
@pytest.mark.m4
@pytest.mark.browser
def test_t3_10_duplicate_merge_reflects_on_detail_page(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    r1 = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "overflowing_tank",
            "description": "Overhead tank overflowing near Kodambakkam",
            "language": "en",
            "lat": 13.0521,
            "lng": 80.2255,
            "landmark": "Kodambakkam Bridge",
            "landmark_en": "Kodambakkam Bridge",
            "confidence": 0.92,
            "urgency": "medium",
            "confirmed": True,
        },
        timeout=5.0,
    )
    assert r1.status_code == 201
    cid = r1.json()["id"]

    r2 = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "overflowing_tank",
            "description": "Same tank spilling water on street",
            "language": "en",
            "lat": 13.0524,
            "lng": 80.2256,
            "landmark": "Kodambakkam Bridge",
            "landmark_en": "Kodambakkam Bridge",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
        timeout=5.0,
    )
    assert r2.status_code == 200
    assert r2.json()["merged"] is True
    assert r2.json()["id"] == cid
    assert r2.json()["report_count"] == 2
    assert float(r2.json()["priority_score"]) == pytest.approx(7.0, abs=0.01)

    goto_page(page, f"{fe.url}/complaint/{cid}")
    expect(page.locator("body")).to_contain_text("Kodambakkam Bridge", use_inner_text=True, timeout=8000)
    body = page.locator("body").inner_text()
    assert re.search(r"\b2\b", body)
    assert re.search(r"\b7(\.0)?\b", body)
    assert errors == []


@pytest.mark.tier3
@pytest.mark.m3
@pytest.mark.m5
@pytest.mark.browser
def test_t3_11_duplicate_merge_boosts_admin_priority_sort(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    comp_a = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "other_water",
            "description": "Low urgency puddle A",
            "language": "en",
            "lat": 13.0100,
            "lng": 80.2100,
            "landmark": "Guindy A",
            "landmark_en": "Guindy A",
            "confidence": 0.9,
            "urgency": "low",
            "confirmed": True,
        },
        timeout=5.0,
    ).json()
    comp_b = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "leaking_pipe",
            "description": "Low urgency leak B",
            "language": "en",
            "lat": 13.0900,
            "lng": 80.2800,
            "landmark": "Royapuram B",
            "landmark_en": "Royapuram B",
            "confidence": 0.9,
            "urgency": "low",
            "confirmed": True,
        },
        timeout=5.0,
    ).json()
    id_a, id_b = comp_a["id"], comp_b["id"]

    for offset in (0.0001, 0.0002):
        m = httpx.post(
            f"{be.url}/complaints",
            json={
                "category": "leaking_pipe",
                "description": "Duplicate leak B",
                "language": "en",
                "lat": 13.0900 + offset,
                "lng": 80.2800,
                "landmark": "Royapuram B",
                "landmark_en": "Royapuram B",
                "confidence": 0.9,
                "urgency": "low",
                "confirmed": True,
            },
            timeout=5.0,
        )
        assert m.status_code == 200 and m.json()["id"] == id_b

    goto_page(page, f"{fe.url}/admin")
    login_browser(page, be.url)
    _select_demo_user(page, "admin_1")
    rows = page.locator("table tbody tr")
    expect(rows).to_have_count(2, timeout=8000)

    first_row_text = rows.nth(0).inner_text()
    second_row_text = rows.nth(1).inner_text()
    assert "Royapuram B" in first_row_text or str(id_b) in first_row_text
    assert "Guindy A" in second_row_text or str(id_a) in second_row_text
    assert re.search(r"\b7(\.0)?\b", first_row_text)
    assert errors == []


@pytest.mark.tier3
@pytest.mark.m4
@pytest.mark.browser
def test_t3_12_community_verify_x3_to_detail_timeline(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    cid = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "broken_tap",
            "description": "Public tap broken at Mylapore Tank",
            "language": "en",
            "lat": 13.0338,
            "lng": 80.2698,
            "landmark": "Mylapore Tank",
            "landmark_en": "Mylapore Tank",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
        timeout=5.0,
    ).json()["id"]

    goto_page(page, f"{fe.url}/verify")
    voters = [
        ("citizen@dropfix.demo", "citizen123", None, "citizen_1"),
        ("c2@dropfix.demo", "secret123", "C2", "citizen_2"),
        ("c3@dropfix.demo", "secret123", "C3", "citizen_3"),
    ]
    for idx, (email, pw, name, user) in enumerate(voters, start=1):
        login_browser(page, be.url, email, pw, name)
        _select_demo_user(page, user)
        confirm_btn = page.get_by_role("button", name=re.compile(r"\bconfirm\b", re.IGNORECASE)).first
        expect(confirm_btn).to_be_visible(timeout=5000)
        with page.expect_response(
            lambda r: f"/complaints/{cid}/verify" in r.url and r.status == 200,
            timeout=8000,
        ) as vres:
            confirm_btn.click()
        vbody = vres.value.json()
        assert vbody["verification_count"] == idx
        if idx == 3:
            assert vbody["status"] == "verified"
            assert vbody["promoted"] is True

    detail = httpx.get(f"{be.url}/complaints/{cid}", timeout=5.0).json()
    assert detail["status"] == "verified"
    assert [h["status"] for h in detail["status_history"]] == ["submitted", "verified"]

    goto_page(page, f"{fe.url}/complaint/{cid}")
    expect(page.locator("body")).to_contain_text(
        re.compile(r"\bverified\b", re.IGNORECASE),
        use_inner_text=True,
        timeout=8000,
    )
    body = page.locator("body").inner_text()
    assert re.search(r"submitted", body, re.IGNORECASE)
    assert re.search(r"verified", body, re.IGNORECASE)
    assert errors == []


@pytest.mark.tier3
@pytest.mark.m4
@pytest.mark.browser
def test_t3_13_community_verify_x3_updates_public_map_filter_bucket(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    cid = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "leaking_pipe",
            "description": "Map bucket promotion test",
            "language": "en",
            "lat": 13.0700,
            "lng": 80.2600,
            "landmark": "Nungambakkam",
            "landmark_en": "Nungambakkam",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
        timeout=5.0,
    ).json()["id"]

    goto_page(page, f"{fe.url}/map")
    wait_for_leaflet_ready(page)
    _apply_filter(page, "submitted", re.compile(r"\bsubmitted\b", re.IGNORECASE))
    expect(_marker_locator(page)).to_have_count(1, timeout=8000)
    _apply_filter(page, "verified", re.compile(r"\bverified\b", re.IGNORECASE))
    expect(_marker_locator(page)).to_have_count(0, timeout=8000)

    goto_page(page, f"{fe.url}/verify")
    for email, pw, name, user in (
        ("citizen@dropfix.demo", "citizen123", None, "citizen_1"),
        ("c2@dropfix.demo", "secret123", "C2", "citizen_2"),
        ("c3@dropfix.demo", "secret123", "C3", "citizen_3"),
    ):
        login_browser(page, be.url, email, pw, name)
        _select_demo_user(page, user)
        btn = page.get_by_role("button", name=re.compile(r"\bconfirm\b", re.IGNORECASE)).first
        expect(btn).to_be_visible(timeout=5000)
        with page.expect_response(
            lambda r: f"/complaints/{cid}/verify" in r.url and r.status == 200,
            timeout=8000,
        ):
            btn.click()

    goto_page(page, f"{fe.url}/map")
    wait_for_leaflet_ready(page)
    _apply_filter(page, "submitted", re.compile(r"\bsubmitted\b", re.IGNORECASE))
    expect(_marker_locator(page)).to_have_count(0, timeout=8000)
    _apply_filter(page, "verified", re.compile(r"\bverified\b", re.IGNORECASE))
    expect(_marker_locator(page)).to_have_count(1, timeout=8000)
    assert errors == []


@pytest.mark.tier3
@pytest.mark.m3
@pytest.mark.m4
@pytest.mark.m5
@pytest.mark.browser
@pytest.mark.api
def test_t3_14_admin_lifecycle_detail_map_and_no_merge_on_resolved(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    cid = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "leaking_pipe",
            "description": "Lifecycle resolved no-merge test",
            "language": "en",
            "lat": 13.0600,
            "lng": 80.2400,
            "landmark": "Chetpet",
            "landmark_en": "Chetpet",
            "confidence": 0.95,
            "urgency": "high",
            "confirmed": True,
        },
        timeout=5.0,
    ).json()["id"]

    goto_page(page, f"{fe.url}/admin")
    login_browser(page, be.url)
    _select_demo_user(page, "admin_1")
    for st in ("forwarded_simulated", "acknowledged", "resolved"):
        _transition_admin_row_status(page, be.url, cid, st)

    goto_page(page, f"{fe.url}/complaint/{cid}")
    expect(page.locator("body")).to_contain_text("Forwarded (simulated)", use_inner_text=True, timeout=8000)
    body = page.locator("body").inner_text()
    assert "Forwarded (simulated)" in body
    assert re.search(r"\backnowledged\b", body, re.IGNORECASE)
    assert re.search(r"\bresolved\b", body, re.IGNORECASE)

    goto_page(page, f"{fe.url}/map")
    wait_for_leaflet_ready(page)
    _apply_filter(page, "resolved", re.compile(r"\bresolved\b", re.IGNORECASE))
    expect(_marker_locator(page)).to_have_count(1, timeout=8000)

    new_res = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "leaking_pipe",
            "description": "New leak 15m from resolved complaint",
            "language": "en",
            "lat": 13.0601,
            "lng": 80.2401,
            "landmark": "Chetpet",
            "landmark_en": "Chetpet",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
        timeout=5.0,
    )
    assert new_res.status_code == 201
    assert new_res.json()["merged"] is False
    assert new_res.json()["id"] != cid
    assert errors == []


@pytest.mark.tier3
@pytest.mark.m4
@pytest.mark.m5
@pytest.mark.browser
def test_t3_15_admin_role_switch_and_community_verify_identity(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    cid = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "overflowing_tank",
            "description": "Role switch and voter identity test",
            "language": "en",
            "lat": 13.0450,
            "lng": 80.2500,
            "landmark": "Alwarpet",
            "landmark_en": "Alwarpet",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
        timeout=5.0,
    ).json()["id"]

    goto_page(page, f"{fe.url}/admin")
    _select_demo_user(page, "citizen_1")
    row = page.locator("table tbody tr").first
    expect(row).to_be_visible(timeout=8000)
    enabled_mut_controls = [
        el
        for el in row.locator("button, select").all()
        if el.is_visible() and el.is_enabled()
    ]
    assert enabled_mut_controls == [], "citizen_1 must not have enabled admin mutation controls"

    goto_page(page, f"{fe.url}/verify")
    login_browser(page, be.url, "citizen@dropfix.demo", "citizen123")
    _select_demo_user(page, "citizen_1")
    with page.expect_response(
        lambda r: f"/complaints/{cid}/verify" in r.url and r.status == 200,
        timeout=8000,
    ):
        page.get_by_role("button", name=re.compile(r"\bconfirm\b", re.IGNORECASE)).first.click()

    # citizen_1 cannot confirm the same complaint a second time (disabled in UI or 409 from API)
    c1_confirm = page.get_by_role("button", name=re.compile(r"\bconfirm\b", re.IGNORECASE)).first
    if c1_confirm.count() > 0 and c1_confirm.is_visible() and c1_confirm.is_enabled():
        with page.expect_response(
            lambda r: f"/complaints/{cid}/verify" in r.url,
            timeout=8000,
        ) as dup_res:
            c1_confirm.click()
        assert dup_res.value.status == 409

    login_browser(page, be.url, "c2@dropfix.demo", "secret123", "C2")
    _select_demo_user(page, "citizen_2")
    with page.expect_response(
        lambda r: f"/complaints/{cid}/verify" in r.url and r.status == 200,
        timeout=8000,
    ):
        page.get_by_role("button", name=re.compile(r"\bconfirm\b", re.IGNORECASE)).first.click()

    goto_page(page, f"{fe.url}/admin")
    login_browser(page, be.url)
    _select_demo_user(page, "admin_1")
    _transition_admin_row_status(page, be.url, cid, "forwarded_simulated")
    detail = httpx.get(f"{be.url}/complaints/{cid}", timeout=5.0).json()
    assert detail["verification_count"] == 2
    assert detail["status"] == "forwarded_simulated"
    assert errors == []


@pytest.mark.tier3
@pytest.mark.m1
@pytest.mark.m3
@pytest.mark.m5
@pytest.mark.browser
def test_t3_16_landing_hindi_cta_noto_fonts_and_waveform_toggle(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors

    # SpeechRecognition shim ONLY for toggling listening state to verify waveform CSS animation.
    context.add_init_script(
        """
        class FakeSpeechRecognition {
            constructor() { this.onstart = null; this.onend = null; }
            start() { if (this.onstart) this.onstart(); }
            stop() { if (this.onend) this.onend(); }
            abort() { if (this.onend) this.onend(); }
        }
        window.SpeechRecognition = FakeSpeechRecognition;
        window.webkitSpeechRecognition = FakeSpeechRecognition;
        """
    )

    goto_page(page, f"{fe.url}/")
    select_language(page, "hi")
    expect(page.locator("body")).to_contain_text(DEVANAGARI_RE, use_inner_text=True, timeout=5000)

    style_check = page.evaluate(
        """() => {
            const toRgba = (cssColor) => {
                const canvas = document.createElement('canvas');
                canvas.width = 1;
                canvas.height = 1;
                const ctx = canvas.getContext('2d');
                ctx.fillStyle = cssColor;
                ctx.fillRect(0, 0, 1, 1);
                return Array.from(ctx.getImageData(0, 0, 1, 1).data);
            };
            const bodyStyle = getComputedStyle(document.body);
            return {
                fontFamily: bodyStyle.fontFamily,
                colorRgba: toRgba(bodyStyle.color),
            };
        }"""
    )
    assert "Noto Sans" in style_check["fontFamily"]
    r, g, b, a = style_check["colorRgba"]
    assert a > 0 and r < 80 and g < 80 and b >= r and b > 0

    report_cta = page.locator("a[href='/report'], button").filter(
        has_text=re.compile(r"report|रिपोर्ट|शिकायत|mic|शुरू", re.IGNORECASE)
    ).first
    report_cta.click()
    expect(page).to_have_url(re.compile(r"/report/?$"), timeout=8000)

    def _has_active_waveform() -> bool:
        return bool(
            page.evaluate(
                """() => Array.from(document.querySelectorAll('*')).some(el => {
                    const cls = typeof el.className === 'string' ? el.className : '';
                    const anim = getComputedStyle(el).animationName;
                    const aria = el.getAttribute('aria-label') || '';
                    return (
                        (cls.includes('wave') || cls.includes('animate-') || aria.toLowerCase().includes('wave'))
                        && anim && anim !== 'none'
                    );
                })"""
            )
        )

    assert _has_active_waveform() is False
    click_mic_button(page)
    page.wait_for_timeout(150)
    assert _has_active_waveform() is True

    stop_btn = page.get_by_role(
        "button", name=re.compile(r"stop|listening|mic|रोक|सुन", re.IGNORECASE)
    ).first
    stop_btn.click()
    page.wait_for_timeout(150)
    assert _has_active_waveform() is False
    assert errors == []


@pytest.mark.tier3
@pytest.mark.m1
@pytest.mark.m2
@pytest.mark.m5
@pytest.mark.browser
@pytest.mark.api
def test_t3_17_simulation_transparency_health_nlp_and_admin(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    be = full_stack_seeded["backend"]
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors

    h = httpx.get(f"{be.url}/health", timeout=5.0).json()
    assert h["demo_mode"] is True

    nlp = httpx.post(
        f"{be.url}/nlp/extract",
        json={"text": "Leaking pipe near Adyar Signal", "lang": "en"},
        timeout=5.0,
    ).json()
    assert nlp["simulated"] is True

    goto_page(page, f"{fe.url}/")
    landing_text = page.locator("body").inner_text()
    assert re.search(r"simulated|demo|not\s+sent\s+to\s+government", landing_text, re.IGNORECASE)

    goto_page(page, f"{fe.url}/admin")
    login_browser(page, be.url)
    _select_demo_user(page, "admin_1")
    expect(page.locator("body")).to_contain_text("Forwarded (simulated)", use_inner_text=True, timeout=8000)
    admin_text = page.locator("body").inner_text()
    assert "Forwarded (simulated)" in admin_text
    assert "forwarded to government" not in admin_text.lower()
    assert "dispatched to municipality" not in admin_text.lower()
    assert errors == []


@pytest.mark.tier3
@pytest.mark.m1
@pytest.mark.m5
@pytest.mark.cli
@pytest.mark.repo
@pytest.mark.api
def test_t3_18_docs_env_example_align_with_live_seed_and_health(empty_db_path: Path) -> None:
    before_live = snapshot_file_state(LIVE_DB_PATH)
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    env_example = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")

    assert "DEMO_MODE" in env_example
    assert "LLM_API_KEY" in env_example
    assert "seed.py" in readme
    assert "/health" in readme
    assert "admin_1" in readme
    assert "citizen_1" in readme

    seed_res = run_seed(empty_db_path)
    assert seed_res.returncode == 0, f"seed.py failed: {seed_res.stderr}"

    be = start_backend(empty_db_path, demo_mode=True, llm_api_key="")
    try:
        health = httpx.get(f"{be.url}/health", timeout=5.0).json()
        assert health["status"] == "ok"
        assert health["demo_mode"] is True
        assert health["complaints_count"] == 20

        rows = fetch_all(empty_db_path, "SELECT urgency, report_count, created_at, priority_score FROM complaints")
        assert len(rows) == 20
        for row in rows:
            expected = compute_priority_score(row["urgency"], int(row["report_count"]), row["created_at"])
            assert float(row["priority_score"]) == pytest.approx(expected, abs=0.01)
    finally:
        be.stop()

    after_live = snapshot_file_state(LIVE_DB_PATH)
    assert after_live == before_live
