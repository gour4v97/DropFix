from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from helpers.servers import start_frontend
from helpers.ui import DEVANAGARI_RE, TAMIL_RE, goto_page, select_language, wait_for_leaflet_ready


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f15_01_mobile_375x812_zero_horizontal_overflow_across_all_6_routes(
    full_stack_seeded: dict[str, object], pw_browser
) -> None:
    fe = full_stack_seeded["frontend"]
    context = pw_browser.new_context(viewport={"width": 375, "height": 812})
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    try:
        for route in ("/", "/report", "/map", "/complaint/1", "/verify", "/admin"):
            goto_page(page, f"{fe.url}{route}")
            if route == "/map":
                wait_for_leaflet_ready(page)
            if route == "/admin":
                admin_btn = page.get_by_role(
                    "button", name=re.compile(r"admin_1|enter\s*admin", re.IGNORECASE)
                ).first
                if admin_btn.count() > 0 and admin_btn.is_visible():
                    admin_btn.click()
            page.wait_for_timeout(200)
            overflow = page.evaluate(
                "({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth })"
            )
            assert overflow["sw"] <= overflow["cw"], f"Horizontal overflow on {route}: {overflow}"
            assert page.locator("nav a").count() >= 4
        assert errors == []
    finally:
        context.close()


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f15_02_desktop_1280x800_layout_integrity(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors
    page.set_viewport_size({"width": 1280, "height": 800})

    for route in ("/", "/admin"):
        goto_page(page, f"{fe.url}{route}")
        if route == "/admin":
            admin_btn = page.get_by_role(
                "button", name=re.compile(r"admin_1|enter\s*admin", re.IGNORECASE)
            ).first
            if admin_btn.count() > 0 and admin_btn.is_visible():
                admin_btn.click()
            expect(page.locator("table")).to_be_visible(timeout=8000)

        overflow = page.evaluate(
            "document.documentElement.scrollWidth > document.documentElement.clientWidth"
        )
        assert overflow is False, f"Desktop horizontal overflow on {route}"

        nav_boxes = [el.bounding_box() for el in page.locator("header nav a").all()]
        nav_boxes = [b for b in nav_boxes if b is not None]
        assert len(nav_boxes) >= 4
        for idx, b1 in enumerate(nav_boxes):
            assert b1["x"] >= 0 and (b1["x"] + b1["width"]) <= 1280
            for b2 in nav_boxes[idx + 1 :]:
                x_overlap = b1["x"] < b2["x"] + b2["width"] and b2["x"] < b1["x"] + b1["width"]
                y_overlap = b1["y"] < b2["y"] + b2["height"] and b2["y"] < b1["y"] + b1["height"]
                assert not (x_overlap and y_overlap), f"Overlapping nav links on {route}: {b1} vs {b2}"
    assert errors == []


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f15_03_unknown_spa_route_handled_gracefully(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    goto_page(page, f"{fe.url}/does-not-exist")
    expect(page.locator("main")).not_to_have_text(re.compile(r"^\s*$"), timeout=5000)
    expect(page.locator("nav a").first).to_be_visible(timeout=5000)
    assert errors == []


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f15_04_backend_offline_health_on_landing_does_not_crash_ui(
    closed_port_url: str, page_with_errors
) -> None:
    fe = start_frontend(closed_port_url)
    page, errors, _ = page_with_errors
    try:
        goto_page(page, f"{fe.url}/")
        expect(page.locator("a[href='/report']").first).to_be_visible(timeout=5000)
        assert page.locator("nav a").count() >= 4
        expect(page.locator("body")).to_contain_text(
            re.compile(r"unreachable|failed|error|offline|unavailable", re.IGNORECASE),
            use_inner_text=True,
            timeout=10000,
        )
        assert errors == []
    finally:
        fe.stop()


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f15_05_rapid_en_ta_hi_script_switching_without_stale_text(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    for route in ("/", "/report"):
        goto_page(page, f"{fe.url}{route}")
        for lang_code, expected_re in (
            ("en", re.compile(r"DropFix|Report", re.IGNORECASE)),
            ("ta", TAMIL_RE),
            ("hi", DEVANAGARI_RE),
            ("en", re.compile(r"DropFix|Report", re.IGNORECASE)),
            ("ta", TAMIL_RE),
            ("hi", DEVANAGARI_RE),
        ):
            select_language(page, lang_code)
            expect(page.locator("html")).to_have_attribute("lang", lang_code, timeout=3000)
            expect(page.locator("main")).to_contain_text(expected_re, use_inner_text=True, timeout=5000)
            body = page.locator("body").inner_text()
            assert "{{" not in body and "}}" not in body
            assert "\ufffd" not in body
    assert errors == []


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f15_06_zero_uncaught_pageerrors_across_full_route_walk(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors

    for route in ("/", "/report", "/map", "/complaint/1", "/verify", "/admin"):
        goto_page(page, f"{fe.url}{route}")
        if route == "/map":
            wait_for_leaflet_ready(page)
        if route == "/admin":
            admin_btn = page.get_by_role(
                "button", name=re.compile(r"admin_1|enter\s*admin", re.IGNORECASE)
            ).first
            if admin_btn.count() > 0 and admin_btn.is_visible():
                admin_btn.click()
                expect(page.locator(".recharts-wrapper").nth(1)).to_be_visible(timeout=8000)
    assert errors == [], f"Uncaught pageerrors detected during route walk: {errors}"
