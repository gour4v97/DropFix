from __future__ import annotations

import json
import re

import httpx
import pytest
from playwright.sync_api import expect

from helpers.db_inspect import STATUSES, count_rows, fetch_all
from helpers.servers import FRONTEND_DIR
from helpers.ui import (
    DEVANAGARI_RE,
    TAMIL_RE,
    advance_to_location_step,
    click_analyze_or_submit_text,
    click_leaflet_map,
    find_report_text_input,
    goto_page,
    login_browser,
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


def _transition_admin_row_status(page, cid: int, target_status: str) -> None:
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


@pytest.mark.tier4
@pytest.mark.browser
def test_t4_01_adyar_burst_pipe_en_guided_report_to_map_to_detail(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    db_path = full_stack_empty["db_path"]
    page, errors, _ = page_with_errors

    goto_page(page, f"{fe.url}/")
    expect(page.locator("body")).to_contain_text(
        re.compile(r"\bok\b|healthy", re.IGNORECASE),
        use_inner_text=True,
        timeout=8000,
    )
    report_cta = page.locator("a[href='/report'], button").filter(
        has_text=re.compile(r"report|start|mic", re.IGNORECASE)
    ).first
    report_cta.click()
    expect(page).to_have_url(re.compile(r"/report/?$"), timeout=8000)

    select_language(page, "en")
    find_report_text_input(page).fill("Main water pipe burst near Adyar Signal flooding the road")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ) as nlp_info:
        click_analyze_or_submit_text(page)
    nlp_data = nlp_info.value.json()
    assert nlp_data["category"] == "leaking_pipe"
    assert nlp_data["urgency"] == "high"
    assert "adyar" in f"{nlp_data['landmark']} {nlp_data['landmark_en']}".lower()

    advance_to_location_step(page)
    click_leaflet_map(page, 140, 140)
    page.wait_for_timeout(300)
    _advance_location_to_confirm(page)
    expect(page.locator("body")).to_contain_text(
        re.compile(r"adyar", re.IGNORECASE), use_inner_text=True, timeout=5000
    )

    with page.expect_response(
        lambda r: r.url.rstrip("/").endswith("/complaints") and r.request.method == "POST",
        timeout=8000,
    ) as post_info:
        _confirm_and_submit(page)
    assert post_info.value.status == 201
    post_body = post_info.value.json()
    cid = post_body["id"]
    assert post_body["status"] == "submitted"
    expect(page.locator("body")).to_contain_text(str(cid), use_inner_text=True, timeout=5000)

    goto_page(page, f"{fe.url}/map")
    wait_for_leaflet_ready(page)
    expect(_marker_locator(page)).to_have_count(1, timeout=8000)
    _marker_locator(page).first.click(force=True)
    popup = page.locator(".leaflet-popup-content").first
    popup.wait_for(state="visible", timeout=5000)
    popup.locator(f"a[href*='/complaint/{cid}']").first.click()

    expect(page).to_have_url(re.compile(rf"/complaint/{cid}/?$"), timeout=8000)
    expect(page.locator("body")).to_contain_text(
        re.compile(r"adyar", re.IGNORECASE), use_inner_text=True, timeout=5000
    )
    detail_text = page.locator("body").inner_text()
    assert re.search(r"leaking[\s_]pipe", detail_text, re.IGNORECASE)
    assert re.search(r"\b1\b", detail_text)
    assert re.search(r"submitted", detail_text, re.IGNORECASE)
    assert count_rows(db_path, "complaints") == 1
    assert errors == []


@pytest.mark.tier4
@pytest.mark.browser
def test_t4_02_mylapore_missing_landmark_tamil_readback_noto_font(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    db_path = full_stack_empty["db_path"]
    page, errors, _ = page_with_errors

    index_html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    css_text = "\n".join(f.read_text(encoding="utf-8") for f in (FRONTEND_DIR / "src").rglob("*.css"))
    combined_fonts = f"{index_html}\n{css_text}"
    assert "Noto Sans Tamil" in combined_fonts or "Noto+Sans+Tamil" in combined_fonts

    goto_page(page, f"{fe.url}/report")
    select_language(page, "ta")
    expect(page.locator("main")).to_contain_text(TAMIL_RE, use_inner_text=True, timeout=5000)
    font_ta = page.evaluate("getComputedStyle(document.body).fontFamily")
    assert "Noto Sans" in font_ta

    find_report_text_input(page).fill("குழாய் உடைந்து தண்ணீர் கசிகிறது")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ) as nlp_info:
        click_analyze_or_submit_text(page)
    nlp_data = nlp_info.value.json()
    assert nlp_data["simulated"] is True
    assert nlp_data["landmark"] == ""
    assert "landmark" in nlp_data["missing"]

    expect(page.locator("body")).to_contain_text(TAMIL_RE, use_inner_text=True, timeout=5000)
    _fill_missing_landmark_if_prompted(page, "கபாலீஸ்வரர் கோவில்")

    advance_to_location_step(page)
    _click_map_center(page)
    _advance_location_to_confirm(page)
    expect(page.locator("body")).to_contain_text(
        "கபாலீஸ்வரர் கோவில்", use_inner_text=True, timeout=5000
    )

    with page.expect_response(
        lambda r: r.url.rstrip("/").endswith("/complaints") and r.request.method == "POST",
        timeout=8000,
    ) as post_info:
        _confirm_and_submit(page)
    assert post_info.value.status == 201
    cid = post_info.value.json()["id"]
    expect(page.locator("body")).to_contain_text(str(cid), use_inner_text=True, timeout=5000)
    expect(page.locator("body")).to_contain_text(TAMIL_RE, use_inner_text=True, timeout=5000)

    rows = fetch_all(db_path, "SELECT language, landmark, status FROM complaints WHERE id = ?", (cid,))
    assert len(rows) == 1
    assert rows[0]["language"] == "ta"
    assert "கபாலீஸ்வரர் கோவில்" in rows[0]["landmark"]
    assert rows[0]["status"] == "submitted"
    assert errors == []


@pytest.mark.tier4
@pytest.mark.browser
def test_t4_03_low_confidence_hindi_report_blocked_until_confirmed_noto_font(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    db_path = full_stack_empty["db_path"]
    page, errors, _ = page_with_errors

    index_html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    css_text = "\n".join(f.read_text(encoding="utf-8") for f in (FRONTEND_DIR / "src").rglob("*.css"))
    combined_fonts = f"{index_html}\n{css_text}"
    assert "Noto Sans Devanagari" in combined_fonts or "Noto+Sans+Devanagari" in combined_fonts

    post_requests: list[dict] = []

    def _on_post(req) -> None:
        if req.url.rstrip("/").endswith("/complaints") and req.method == "POST":
            post_requests.append(req.post_data_json or {})

    page.on("request", _on_post)
    goto_page(page, f"{fe.url}/report")
    select_language(page, "hi")
    expect(page.locator("main")).to_contain_text(DEVANAGARI_RE, use_inner_text=True, timeout=5000)
    font_hi = page.evaluate("getComputedStyle(document.body).fontFamily")
    assert "Noto Sans" in font_hi

    find_report_text_input(page).fill("यहाँ पानी की दिक्कत है")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ) as nlp_info:
        click_analyze_or_submit_text(page)
    nlp_data = nlp_info.value.json()
    assert float(nlp_data["confidence"]) < 0.6
    if "landmark" in nlp_data.get("missing", []):
        _fill_missing_landmark_if_prompted(page, "अन्ना नगर")

    advance_to_location_step(page)
    _click_map_center(page)
    _advance_location_to_confirm(page)
    page.wait_for_timeout(300)
    assert post_requests == [], "Low-confidence Hindi report must not auto-submit"

    submit_only = page.get_by_role("button", name=re.compile(r"yes,\s*submit|हाँ,\s*दर्ज|^submit|जमा|दर्ज", re.IGNORECASE)).first
    confirm_chk = page.locator("input[type='checkbox']").first
    expect(confirm_chk).to_be_visible(timeout=5000)
    if submit_only.count() > 0 and submit_only.is_visible():
        assert not submit_only.is_enabled()
    confirm_chk.check()

    with page.expect_response(
        lambda r: r.url.rstrip("/").endswith("/complaints") and r.request.method == "POST",
        timeout=8000,
    ) as post_info:
        _confirm_and_submit(page)
    assert post_info.value.status == 201
    cid = post_info.value.json()["id"]
    assert count_rows(db_path, "complaints") == 1

    goto_page(page, f"{fe.url}/complaint/{cid}")
    expect(page.locator("body")).to_contain_text(DEVANAGARI_RE, use_inner_text=True, timeout=8000)
    assert errors == []


@pytest.mark.tier4
@pytest.mark.browser
def test_t4_04_trilingual_en_tanglish_hinglish_100m_merge_velachery_priority(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    db_path = full_stack_empty["db_path"]
    page, errors, _ = page_with_errors

    # Citizen 1: English report at map center
    goto_page(page, f"{fe.url}/report")
    select_language(page, "en")
    find_report_text_input(page).fill("Burst water pipe near Velachery bus stand")
    with page.expect_response(lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000):
        click_analyze_or_submit_text(page)
    advance_to_location_step(page)
    _click_map_center(page)
    with page.expect_response(
        lambda r: r.url.rstrip("/").endswith("/complaints") and r.request.method == "POST",
        timeout=8000,
    ) as post1:
        _confirm_and_submit(page)
    assert post1.value.status == 201
    c1 = post1.value.json()
    cid = c1["id"]
    base_score = float(c1["priority_score"])

    # Citizen 2: Tanglish report at same map center -> merges into #C1
    goto_page(page, f"{fe.url}/report")
    select_language(page, "ta")
    find_report_text_input(page).fill("Velachery bus stand kitta pipe udainju thanni poguthu")
    with page.expect_response(lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000) as n2:
        click_analyze_or_submit_text(page)
    assert n2.value.json()["category"] == "leaking_pipe"
    advance_to_location_step(page)
    _click_map_center(page)
    with page.expect_response(
        lambda r: r.url.rstrip("/").endswith("/complaints") and r.request.method == "POST",
        timeout=8000,
    ) as post2:
        _confirm_and_submit(page)
    assert post2.value.status == 200
    assert post2.value.json()["merged"] is True
    assert post2.value.json()["id"] == cid
    expect(page.locator("body")).to_contain_text(
        re.compile(
            r"merged with existing report|ஏற்கனவே உள்ள புகார்.*இணைக்கப்பட்டது",
            re.IGNORECASE,
        ),
        use_inner_text=True,
        timeout=5000,
    )
    expect(page.locator("body")).to_contain_text(str(cid), use_inner_text=True, timeout=5000)

    # Citizen 3: Hinglish report at same map center -> merges into #C1
    goto_page(page, f"{fe.url}/report")
    select_language(page, "hi")
    find_report_text_input(page).fill("Velachery ke paas pipe leak ho raha hai")
    with page.expect_response(lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000) as n3:
        click_analyze_or_submit_text(page)
    assert n3.value.json()["category"] == "leaking_pipe"
    advance_to_location_step(page)
    _click_map_center(page)
    with page.expect_response(
        lambda r: r.url.rstrip("/").endswith("/complaints") and r.request.method == "POST",
        timeout=8000,
    ) as post3:
        _confirm_and_submit(page)
    assert post3.value.status == 200
    b3 = post3.value.json()
    assert b3["merged"] is True
    assert b3["id"] == cid
    assert b3["report_count"] == 3
    assert float(b3["priority_score"]) == pytest.approx(base_score + 4.0, abs=0.01)
    expect(page.locator("body")).to_contain_text(
        re.compile(
            r"merged with existing report|मौजूदा शिकायत.*मिला दिया गया",
            re.IGNORECASE,
        ),
        use_inner_text=True,
        timeout=5000,
    )
    expect(page.locator("body")).to_contain_text(str(cid), use_inner_text=True, timeout=5000)

    goto_page(page, f"{fe.url}/complaint/{cid}")
    expect(page.locator("body")).to_contain_text(
        re.compile(r"\b3\b"), use_inner_text=True, timeout=8000
    )

    goto_page(page, f"{fe.url}/admin")
    _select_demo_user(page, "admin_1")
    first_row = page.locator("table tbody tr").first
    expect(first_row).to_be_visible(timeout=8000)
    assert str(cid) in first_row.inner_text()
    assert count_rows(db_path, "complaints") == 1
    assert errors == []


@pytest.mark.tier4
@pytest.mark.browser
def test_t4_05_non_merge_boundaries_resolved_same_cat_and_open_diff_cat(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    db_path = full_stack_empty["db_path"]
    page, errors, _ = page_with_errors

    # Create #A at map center [13.0827, 80.2707] and mark resolved on /admin
    comp_a = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "overflowing_tank",
            "description": "Overhead tank overflowing at Central",
            "language": "en",
            "lat": 13.0827,
            "lng": 80.2707,
            "landmark": "Chennai Central",
            "landmark_en": "Chennai Central",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
        timeout=5.0,
    ).json()
    id_a = comp_a["id"]

    goto_page(page, f"{fe.url}/admin")
    login_browser(page, be.url)
    _select_demo_user(page, "admin_1")
    _transition_admin_row_status(page, id_a, "resolved")

    # Citizen submits #B (overflowing_tank) at map center -> must NOT merge with resolved #A
    goto_page(page, f"{fe.url}/report")
    select_language(page, "en")
    find_report_text_input(page).fill("Water tank overflowing near Chennai Central")
    with page.expect_response(lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000):
        click_analyze_or_submit_text(page)
    advance_to_location_step(page)
    _click_map_center(page)
    with page.expect_response(
        lambda r: r.url.rstrip("/").endswith("/complaints") and r.request.method == "POST",
        timeout=8000,
    ) as post_b:
        _confirm_and_submit(page)
    assert post_b.value.status == 201
    id_b = post_b.value.json()["id"]
    assert post_b.value.json()["merged"] is False
    assert id_b != id_a

    # Citizen submits #C (broken_tap) at map center -> must NOT merge with open overflowing_tank #B
    goto_page(page, f"{fe.url}/report")
    select_language(page, "en")
    find_report_text_input(page).fill("Public tap broken near Chennai Central")
    with page.expect_response(lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000):
        click_analyze_or_submit_text(page)
    advance_to_location_step(page)
    _click_map_center(page)
    with page.expect_response(
        lambda r: r.url.rstrip("/").endswith("/complaints") and r.request.method == "POST",
        timeout=8000,
    ) as post_c:
        _confirm_and_submit(page)
    assert post_c.value.status == 201
    id_c = post_c.value.json()["id"]
    assert post_c.value.json()["merged"] is False
    assert id_c not in {id_a, id_b}

    goto_page(page, f"{fe.url}/map")
    wait_for_leaflet_ready(page)
    expect(_marker_locator(page)).to_have_count(3, timeout=8000)
    assert count_rows(db_path, "complaints") == 3
    assert errors == []


@pytest.mark.tier4
@pytest.mark.browser
def test_t4_06_end_to_end_lifecycle_citizen_verify_admin_resolved(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    # Step 1: Citizen submits broken_tap #L1
    goto_page(page, f"{fe.url}/report")
    select_language(page, "en")
    find_report_text_input(page).fill("Public tap broken near Thiruvanmiyur bus stand")
    with page.expect_response(lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000):
        click_analyze_or_submit_text(page)
    advance_to_location_step(page)
    _click_map_center(page)
    with page.expect_response(
        lambda r: r.url.rstrip("/").endswith("/complaints") and r.request.method == "POST",
        timeout=8000,
    ) as post_info:
        _confirm_and_submit(page)
    assert post_info.value.status == 201
    cid = post_info.value.json()["id"]

    # Step 2: Community verification on /verify
    goto_page(page, f"{fe.url}/verify")
    login_browser(page, be.url, "citizen@dropfix.demo", "citizen123")
    _select_demo_user(page, "citizen_1")
    with page.expect_response(
        lambda r: f"/complaints/{cid}/verify" in r.url and r.status == 200, timeout=8000
    ) as v1:
        page.get_by_role("button", name=re.compile(r"\bconfirm\b", re.IGNORECASE)).first.click()
    assert v1.value.json()["verification_count"] == 1

    # Duplicate confirm by citizen_1 blocked (disabled/hidden or 409)
    dup_btn = page.get_by_role("button", name=re.compile(r"\bconfirm\b", re.IGNORECASE)).first
    if dup_btn.count() > 0 and dup_btn.is_visible() and dup_btn.is_enabled():
        with page.expect_response(lambda r: f"/complaints/{cid}/verify" in r.url, timeout=8000) as dup:
            dup_btn.click()
        assert dup.value.status == 409

    # citizen_2 votes Incorrect -> count stays 1, status stays submitted
    login_browser(page, be.url, "c2@dropfix.demo", "secret123", "C2")
    _select_demo_user(page, "citizen_2")
    with page.expect_response(
        lambda r: f"/complaints/{cid}/verify" in r.url and r.status == 200, timeout=8000
    ) as v2_inc:
        page.get_by_role("button", name=re.compile(r"\bincorrect\b", re.IGNORECASE)).first.click()
    assert v2_inc.value.json()["verification_count"] == 1
    assert v2_inc.value.json()["status"] == "submitted"

    # citizen_3 and citizen_4 confirm -> count reaches 3 -> promoted to verified
    for idx, (email, pw, name, voter) in enumerate(
        (
            ("c3@dropfix.demo", "secret123", "C3", "citizen_3"),
            ("c4@dropfix.demo", "secret123", "C4", "citizen_4"),
        ),
        start=2,
    ):
        login_browser(page, be.url, email, pw, name)
        _select_demo_user(page, voter)
        with page.expect_response(
            lambda r: f"/complaints/{cid}/verify" in r.url and r.status == 200, timeout=8000
        ) as v_ok:
            page.get_by_role("button", name=re.compile(r"\bconfirm\b", re.IGNORECASE)).first.click()
        body = v_ok.value.json()
        assert body["verification_count"] == idx
        if idx == 3:
            assert body["status"] == "verified"
            assert body["promoted"] is True

    # Step 3: Admin transitions verified -> forwarded_simulated -> acknowledged -> resolved
    goto_page(page, f"{fe.url}/admin")
    login_browser(page, be.url)
    _select_demo_user(page, "admin_1")
    _apply_filter(page, "verified", re.compile(r"\bverified\b", re.IGNORECASE))
    for next_status in ("forwarded_simulated", "acknowledged", "resolved"):
        _transition_admin_row_status(page, cid, next_status)
        if next_status == "forwarded_simulated":
            # Reset status filter to All so row remains visible after transitioning away from verified
            status_sel = page.locator("select").filter(has_text="Forwarded (simulated)").first
            if status_sel.count() > 0:
                status_sel.select_option("")

    # Step 4: Detail timeline + Admin KPIs & Recharts reflect resolved
    goto_page(page, f"{fe.url}/complaint/{cid}")
    expect(page.locator("body")).to_contain_text(
        "Forwarded (simulated)", use_inner_text=True, timeout=8000
    )
    detail_api = httpx.get(f"{be.url}/complaints/{cid}", timeout=5.0).json()
    assert [h["status"] for h in detail_api["status_history"]] == [
        "submitted",
        "verified",
        "forwarded_simulated",
        "acknowledged",
        "resolved",
    ]
    detail_text = page.locator("body").inner_text()
    assert "Forwarded (simulated)" in detail_text
    assert re.search(r"resolved", detail_text, re.IGNORECASE)

    goto_page(page, f"{fe.url}/admin")
    login_browser(page, be.url)
    _select_demo_user(page, "admin_1")
    expect(page.locator(".recharts-wrapper").nth(1)).to_be_visible(timeout=8000)
    assert re.search(r"resolved", page.locator("body").inner_text(), re.IGNORECASE)
    assert errors == []


@pytest.mark.tier4
@pytest.mark.browser
def test_t4_07_seeded_chennai_exploration_map_filtering_and_detail_deeplink(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    be = full_stack_seeded["backend"]
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors

    goto_page(page, f"{fe.url}/")
    expect(page.locator("body")).to_contain_text(
        re.compile(r"\b20\b"), use_inner_text=True, timeout=8000
    )

    goto_page(page, f"{fe.url}/map")
    wait_for_leaflet_ready(page)
    expect(_marker_locator(page)).to_have_count(20, timeout=8000)

    expected = httpx.get(
        f"{be.url}/complaints",
        params={"category": "overflowing_tank", "status": "forwarded_simulated"},
        timeout=5.0,
    ).json()
    assert len(expected) >= 1
    target_id = expected[0]["id"]

    _apply_filter(page, "overflowing_tank", re.compile(r"overflowing|tank", re.IGNORECASE))
    _apply_filter(page, "forwarded_simulated", re.compile(r"Forwarded\s*\(simulated\)", re.IGNORECASE))
    expect(_marker_locator(page)).to_have_count(len(expected), timeout=8000)

    _marker_locator(page).first.click(force=True)
    popup = page.locator(".leaflet-popup-content").first
    popup.wait_for(state="visible", timeout=5000)
    assert "Forwarded (simulated)" in popup.inner_text()
    popup.locator(f"a[href*='/complaint/{target_id}'], a[href*='/complaint/']").first.click()

    expect(page).to_have_url(re.compile(r"/complaint/\d+/?$"), timeout=8000)
    expect(page.locator("body")).to_contain_text(
        "Forwarded (simulated)", use_inner_text=True, timeout=8000
    )

    goto_page(page, f"{fe.url}/map")
    wait_for_leaflet_ready(page)
    expect(_marker_locator(page)).to_have_count(20, timeout=8000)
    assert errors == []


@pytest.mark.tier4
@pytest.mark.browser
def test_t4_08_admin_role_switch_guard_kpi_invariants_and_honesty_audit(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    be = full_stack_seeded["backend"]
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors

    goto_page(page, f"{fe.url}/admin")
    _select_demo_user(page, "citizen_1")
    first_row = page.locator("table tbody tr").first
    expect(first_row).to_be_visible(timeout=8000)
    citizen_enabled_actions = [
        el
        for el in first_row.locator("button, select").all()
        if el.is_visible() and el.is_enabled()
    ]
    assert citizen_enabled_actions == []

    login_browser(page, be.url)
    _select_demo_user(page, "admin_1")
    expect(page.locator(".recharts-wrapper").nth(1)).to_be_visible(timeout=8000)

    all_complaints = httpx.get(f"{be.url}/complaints", timeout=5.0).json()
    counts = {st: sum(1 for c in all_complaints if c["status"] == st) for st in STATUSES}
    assert sum(counts.values()) == len(all_complaints) == 20
    admin_body = page.locator("body").inner_text()
    for cnt in counts.values():
        assert re.search(rf"\b{cnt}\b", admin_body)

    submitted_item = next(c for c in all_complaints if c["status"] == "submitted")
    cid = submitted_item["id"]
    _transition_admin_row_status(page, cid, "forwarded_simulated")

    for route in ("/admin", "/map", f"/complaint/{cid}"):
        goto_page(page, f"{fe.url}{route}")
        expect(page.locator("body")).to_contain_text(
            "Forwarded (simulated)", use_inner_text=True, timeout=8000
        )
        txt = page.locator("body").inner_text().lower()
        assert "forwarded to government" not in txt
        assert "sent to government" not in txt
        assert "dispatched to municipality" not in txt
    assert errors == []


@pytest.mark.tier4
@pytest.mark.browser
def test_t4_09_responsive_mobile_375x812_walk_all_routes_and_languages(
    full_stack_seeded: dict[str, object], pw_browser
) -> None:
    fe = full_stack_seeded["frontend"]
    context = pw_browser.new_context(viewport={"width": 375, "height": 812})
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    try:
        goto_page(page, f"{fe.url}/")
        for lang_code, script_re in (
            ("en", re.compile(r"DropFix", re.IGNORECASE)),
            ("ta", TAMIL_RE),
            ("hi", DEVANAGARI_RE),
        ):
            select_language(page, lang_code)
            expect(page.locator("body")).to_contain_text(script_re, use_inner_text=True, timeout=5000)
            overflow = page.evaluate(
                "document.documentElement.scrollWidth > document.documentElement.clientWidth"
            )
            assert overflow is False, f"Horizontal overflow on / for lang={lang_code}"

        select_language(page, "en")
        for route in ("/report", "/map", "/verify", "/admin", "/complaint/1"):
            goto_page(page, f"{fe.url}{route}")
            if route == "/map":
                wait_for_leaflet_ready(page)
            page.wait_for_timeout(250)
            overflow = page.evaluate(
                "document.documentElement.scrollWidth > document.documentElement.clientWidth"
            )
            assert overflow is False, f"Horizontal overflow on {route} at 375x812"
            assert page.locator("nav a").count() >= 4
        assert errors == []
    finally:
        context.close()


@pytest.mark.tier4
@pytest.mark.browser
def test_t4_10_error_recovery_geolocation_denied_empty_input_and_404_detail(
    full_stack_empty: dict[str, object], pw_browser
) -> None:
    fe = full_stack_empty["frontend"]
    db_path = full_stack_empty["db_path"]
    context = pw_browser.new_context(viewport={"width": 1280, "height": 800}, permissions=[])
    page = context.new_page()
    errors: list[str] = []
    nlp_calls: list[int] = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on(
        "response",
        lambda r: nlp_calls.append(r.status) if "/nlp/extract" in r.url else None,
    )
    try:
        goto_page(page, f"{fe.url}/report")
        select_language(page, "en")
        find_report_text_input(page).fill("   ")
        analyze_btn = page.get_by_role(
            "button",
            name=re.compile(r"analyze|extract|submit|send|continue|next", re.IGNORECASE),
        ).first
        if analyze_btn.is_enabled():
            analyze_btn.click()
            page.wait_for_timeout(300)
        assert count_rows(db_path, "complaints") == 0
        assert nlp_calls == [] or all(code == 422 for code in nlp_calls)

        find_report_text_input(page).fill("Water pipe burst near Anna Nagar Arch")
        with page.expect_response(lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000):
            click_analyze_or_submit_text(page)
        advance_to_location_step(page)

        gps_btn = page.get_by_role(
            "button", name=re.compile(r"gps|current\s*location|my\s*gps", re.IGNORECASE)
        ).first
        if gps_btn.count() > 0 and gps_btn.is_visible():
            gps_btn.click()
            page.wait_for_timeout(400)

        click_leaflet_map(page, 140, 140)
        page.wait_for_timeout(300)
        with page.expect_response(
            lambda r: r.url.rstrip("/").endswith("/complaints") and r.request.method == "POST",
            timeout=8000,
        ) as post_info:
            _confirm_and_submit(page)
        assert post_info.value.status == 201
        assert count_rows(db_path, "complaints") == 1

        goto_page(page, f"{fe.url}/complaint/999999")
        expect(page.locator("body")).to_contain_text(
            re.compile(r"not\s*found|missing|404", re.IGNORECASE),
            use_inner_text=True,
            timeout=8000,
        )
        map_link = page.locator("a[href='/map']").first
        expect(map_link).to_be_visible(timeout=5000)
        map_link.click()
        expect(page).to_have_url(re.compile(r"/map/?$"), timeout=8000)
        assert errors == []
    finally:
        context.close()
