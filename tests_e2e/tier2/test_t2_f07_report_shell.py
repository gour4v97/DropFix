from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from helpers.servers import start_frontend
from helpers.ui import (
    click_analyze_or_submit_text,
    find_report_text_input,
    goto_page,
)


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f7_01_empty_and_whitespace_submit_shows_validation_error(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors
    nlp_requests: list[str] = []
    page.on("request", lambda req: nlp_requests.append(req.url) if "/nlp/extract" in req.url else None)

    goto_page(page, f"{fe.url}/report")
    inp = find_report_text_input(page)

    for blank in ("", "   \n\t "):
        inp.fill(blank)
        click_analyze_or_submit_text(page)
        expect(page.locator("body")).to_contain_text(
            re.compile(r"Please speak or type a description", re.IGNORECASE),
            use_inner_text=True,
            timeout=5000,
        )

    assert nlp_requests == []
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f7_02_mobile_viewport_long_input_has_no_horizontal_overflow(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors
    page.set_viewport_size({"width": 375, "height": 812})

    goto_page(page, f"{fe.url}/report")
    long_text = ("Water pipe leaking continuously near Adyar Bus Stand. " * 30)[:1500]
    inp = find_report_text_input(page)
    inp.fill(long_text)

    overflow = page.evaluate(
        "({ scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth })"
    )
    assert overflow["scrollWidth"] <= overflow["innerWidth"], f"Horizontal overflow detected: {overflow}"

    analyze_btn = page.get_by_role("button", name=re.compile(r"Analyze Report", re.IGNORECASE)).first
    box = analyze_btn.bounding_box()
    assert box is not None and box["x"] >= 0 and (box["x"] + box["width"]) <= 375
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f7_03_xss_payload_is_escaped_without_script_execution(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors
    dialogs: list[str] = []
    page.on("dialog", lambda dlg: (dialogs.append(dlg.message), dlg.dismiss()))

    xss_payload = '<script>window.__xss=1</script><img src=x onerror="window.__xss=2"> pipe leak near Marina'
    goto_page(page, f"{fe.url}/report")
    inp = find_report_text_input(page)
    inp.fill(xss_payload)
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ):
        click_analyze_or_submit_text(page)

    expect(page.locator("body")).to_contain_text(
        re.compile(r"Extracted Details", re.IGNORECASE),
        use_inner_text=True,
        timeout=5000,
    )
    assert page.evaluate("window.__xss") is None
    assert dialogs == []
    assert "<script>" in page.locator("body").inner_text()
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f7_04_unreachable_backend_shows_error_and_preserves_user_input(
    closed_port_url: str, page_with_errors
) -> None:
    fe = start_frontend(closed_port_url)
    page, errors, _ = page_with_errors
    try:
        goto_page(page, f"{fe.url}/report")
        typed = "Broken water pipe near Adyar Signal"
        inp = find_report_text_input(page)
        inp.fill(typed)
        click_analyze_or_submit_text(page)

        expect(page.locator("body")).to_contain_text(
            re.compile(r"Extraction failed", re.IGNORECASE),
            use_inner_text=True,
            timeout=10000,
        )
        expect(find_report_text_input(page)).to_have_value(typed)
        assert errors == []
    finally:
        fe.stop()


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f7_05_report_controls_keyboard_accessible_and_mic_hitbox_at_least_44px(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        window.SpeechRecognition = class {
            start() {}
            stop() {}
            abort() {}
        };
        window.webkitSpeechRecognition = window.SpeechRecognition;
        """
    )

    goto_page(page, f"{fe.url}/report")
    mic = page.get_by_role(
        "button", name=re.compile(r"mic|speak|voice|Start speaking", re.IGNORECASE)
    ).first
    box = mic.bounding_box()
    assert box is not None and box["width"] >= 44 and box["height"] >= 44

    focused_tags: list[str] = []
    for _ in range(18):
        page.keyboard.press("Tab")
        info = page.evaluate(
            "(() => { const el = document.activeElement; return el ? el.tagName + ':' + (el.getAttribute('aria-label') || el.id || el.innerText || '').trim().slice(0, 30) : ''; })()"
        )
        focused_tags.append(info)

    joined = " | ".join(focused_tags)
    assert "TEXTAREA:report-desc" in joined, f"Textarea not reachable via Tab: {focused_tags}"
    assert any("Start speaking" in item for item in focused_tags), (
        f"Mic button not reachable via Tab: {focused_tags}"
    )
    assert errors == []
