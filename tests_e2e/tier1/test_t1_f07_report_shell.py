from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from helpers.ui import (
    DEVANAGARI_RE,
    TAMIL_RE,
    click_analyze_or_submit_text,
    click_mic_button,
    find_report_text_input,
    goto_page,
    select_language,
)


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f7_01_report_shell_renders_toggles_mic_transcript_and_fallback(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/report")

    for label in ("English", "தமிழ்", "हिन्दी"):
        expect(page.get_by_role("button", name=re.compile(label)).first).to_be_visible()

    mic = page.get_by_role(
        "button", name=re.compile(r"mic|speak|voice|record|talk|listen", re.IGNORECASE)
    ).first
    expect(mic).to_be_visible()
    inp = find_report_text_input(page)
    expect(inp).to_be_visible()
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f7_02_report_language_toggle_switches_ui_to_ta_hi_en(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/report")

    select_language(page, "ta")
    expect(page.locator("main")).to_contain_text(TAMIL_RE, timeout=5000)

    select_language(page, "hi")
    expect(page.locator("main")).to_contain_text(DEVANAGARI_RE, timeout=5000)

    select_language(page, "en")
    en_re = re.compile(r"report|speak|pipe|water|submit|analyze", re.IGNORECASE)
    expect(page.locator("main")).to_contain_text(en_re, timeout=5000)
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f7_03_english_text_fallback_calls_real_nlp_extract(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors
    nlp_statuses: list[int] = []
    page.on(
        "response",
        lambda r: nlp_statuses.append(r.status) if "/nlp/extract" in r.url else None,
    )

    goto_page(page, f"{fe.url}/report")
    select_language(page, "en")
    inp = find_report_text_input(page)
    inp.fill("Water pipe leaking near Anna Nagar tower")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ):
        click_analyze_or_submit_text(page)

    expect(page.locator("body")).to_contain_text(
        re.compile(r"leaking[\s_]pipe", re.IGNORECASE), timeout=5000
    )
    assert 200 in nlp_statuses, f"Expected real POST /nlp/extract -> 200, got {nlp_statuses}"
    body = page.locator("body").inner_text()
    assert re.search(r"leaking[\s_]pipe", body, re.IGNORECASE)
    assert "Anna Nagar" in body
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f7_04_tamil_and_hindi_text_fallback_call_real_nlp_extract(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors
    nlp_statuses: list[int] = []
    page.on(
        "response",
        lambda r: nlp_statuses.append(r.status) if "/nlp/extract" in r.url else None,
    )

    goto_page(page, f"{fe.url}/report")
    select_language(page, "ta")
    inp = find_report_text_input(page)
    inp.fill("அடையாறு அருகே குழாய் உடைந்துள்ளது")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ):
        click_analyze_or_submit_text(page)
    expect(page.locator("body")).to_contain_text(
        re.compile(r"leaking[\s_]pipe|குழாய்", re.IGNORECASE), timeout=5000
    )
    ta_body = page.locator("body").inner_text()
    assert re.search(r"Adyar|அடையாறு", ta_body, re.IGNORECASE)

    # Navigate cleanly back to /report so M3's wizard state resets before Hindi extraction
    goto_page(page, f"{fe.url}/report")
    select_language(page, "hi")
    inp = find_report_text_input(page)
    inp.fill("टी नगर के पास नल टूटा है")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ):
        click_analyze_or_submit_text(page)
    expect(page.locator("body")).to_contain_text(
        re.compile(r"broken[\s_]tap|नल", re.IGNORECASE), timeout=5000
    )
    hi_body = page.locator("body").inner_text()
    assert re.search(r"T\.?\s*Nagar|टी\s*नगर", hi_body, re.IGNORECASE)
    assert nlp_statuses.count(200) >= 2
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f7_05_mic_button_prominent_and_text_fallback_accessible_after_click(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/report")

    mic = click_mic_button(page)
    box = mic.bounding_box()
    assert box is not None and box["width"] >= 44 and box["height"] >= 44
    page.wait_for_timeout(300)

    inp = find_report_text_input(page)
    assert inp.is_visible() and inp.is_enabled()
    assert errors == []
