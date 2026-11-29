from __future__ import annotations

import re

import httpx
import pytest
from playwright.sync_api import expect

from helpers.servers import start_frontend
from helpers.ui import auth_headers, goto_page, wait_for_leaflet_ready


def _get_marker_locator(page):
    return page.locator(".leaflet-marker-icon, path.leaflet-interactive")


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f11_01_zero_matching_filters_shows_clean_empty_state(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    r = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "leaking_pipe",
            "description": "Only leaking pipe submitted",
            "language": "en",
            "lat": 13.0827,
            "lng": 80.2707,
            "landmark": "Egmore",
            "landmark_en": "Egmore",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
        timeout=5.0,
    )
    assert r.status_code == 201

    goto_page(page, f"{fe.url}/map")
    wait_for_leaflet_ready(page)
    expect(_get_marker_locator(page)).to_have_count(1, timeout=8000)

    cat_select = page.locator("select").filter(has_text=re.compile(r"broken|tap", re.IGNORECASE)).first
    if cat_select.count() > 0:
        cat_select.select_option("broken_tap")
    else:
        page.get_by_role("button", name=re.compile(r"broken\s*tap", re.IGNORECASE)).first.click()

    status_select = page.locator("select").filter(has_text=re.compile(r"resolved", re.IGNORECASE)).first
    if status_select.count() > 0:
        status_select.select_option("resolved")
    else:
        page.get_by_role("button", name=re.compile(r"\bresolved\b", re.IGNORECASE)).first.click()

    expect(_get_marker_locator(page)).to_have_count(0, timeout=8000)
    wait_for_leaflet_ready(page)
    expect(page.locator("body")).to_contain_text(
        re.compile(r"no\s+complaints|0\s+complaints|empty|no\s+matching|none", re.IGNORECASE),
        use_inner_text=True,
        timeout=5000,
    )
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f11_02_invalid_filter_params_return_422(api_empty: httpx.Client) -> None:
    for params in (
        {"category": "invalid_cat"},
        {"status": "bogus"},
        {"sort": "random"},
    ):
        res = api_empty.get("/complaints", params=params)
        assert res.status_code == 422, f"Expected 422 for {params}, got {res.status_code}"


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f11_03_distinct_status_colors_across_all_5_statuses(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    statuses_and_coords = [
        ("submitted", 13.0100, 80.2100),
        ("verified", 13.0400, 80.2300),
        ("forwarded_simulated", 13.0700, 80.2500),
        ("acknowledged", 13.1000, 80.2700),
        ("resolved", 13.1300, 80.2900),
    ]
    for st, lat, lng in statuses_and_coords:
        c = httpx.post(
            f"{be.url}/complaints",
            json={
                "category": "leaking_pipe",
                "description": f"Status marker {st}",
                "language": "en",
                "lat": lat,
                "lng": lng,
                "landmark": f"Point {st}",
                "landmark_en": f"Point {st}",
                "confidence": 0.9,
                "urgency": "medium",
                "confirmed": True,
            },
            timeout=5.0,
        ).json()
        if st != "submitted":
            p = httpx.patch(
                f"{be.url}/complaints/{c['id']}/status",
                json={"status": st, "changed_by": "admin_1", "note": st},
                headers=auth_headers(be.url),
                timeout=5.0,
            )
            assert p.status_code == 200

    goto_page(page, f"{fe.url}/map")
    wait_for_leaflet_ready(page)
    expect(_get_marker_locator(page)).to_have_count(5, timeout=8000)

    # Normalize CSS colors (including oklch) to RGBA via <canvas>
    signatures = page.evaluate(
        """() => {
            const toRgba = (cssColor) => {
                if (!cssColor || cssColor === 'none' || cssColor === 'transparent') return null;
                const canvas = document.createElement('canvas');
                canvas.width = 1;
                canvas.height = 1;
                const ctx = canvas.getContext('2d');
                ctx.clearRect(0, 0, 1, 1);
                ctx.fillStyle = cssColor;
                ctx.fillRect(0, 0, 1, 1);
                return Array.from(ctx.getImageData(0, 0, 1, 1).data).join(',');
            };
            const markers = Array.from(
                document.querySelectorAll('.leaflet-marker-icon, path.leaflet-interactive')
            );
            return markers.map((el) => {
                const cs = getComputedStyle(el);
                const inner = el.querySelector('*');
                const ics = inner ? getComputedStyle(inner) : null;
                const fill = el.getAttribute('fill') || cs.fill;
                const stroke = el.getAttribute('stroke') || cs.stroke;
                const bg = cs.backgroundColor;
                const innerBg = ics ? (ics.backgroundColor || ics.fill) : null;
                return {
                    fillRgba: toRgba(fill),
                    strokeRgba: toRgba(stroke),
                    bgRgba: toRgba(bg),
                    innerBgRgba: toRgba(innerBg),
                    src: el.getAttribute('src') || '',
                    cls: typeof el.className === 'string' ? el.className : (el.className?.baseVal || ''),
                };
            });
        }"""
    )
    assert len(signatures) == 5
    visual_keys = {
        (s["fillRgba"], s["strokeRgba"], s["bgRgba"], s["innerBgRgba"], s["src"], s["cls"])
        for s in signatures
    }
    assert len(visual_keys) == 5, f"Expected 5 distinct status marker styles, got: {signatures}"

    body = page.locator("body").inner_text()
    for label in ("Submitted", "Verified", "Forwarded (simulated)", "Acknowledged", "Resolved"):
        assert re.search(re.escape(label), body, re.IGNORECASE), f"Missing legend status '{label}'"
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f11_04_special_characters_and_xss_payloads_safe_in_popup(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    dialogs: list[str] = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))

    r = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "other_water",
            "description": "पानी <img src=x onerror=alert(1)>",
            "language": "ta",
            "lat": 13.0827,
            "lng": 80.2707,
            "landmark": "<script>alert(1)</script> மயிலாப்பூர்",
            "landmark_en": "Mylapore",
            "confidence": 0.9,
            "urgency": "high",
            "confirmed": True,
        },
        timeout=5.0,
    )
    assert r.status_code == 201

    goto_page(page, f"{fe.url}/map")
    wait_for_leaflet_ready(page)
    expect(_get_marker_locator(page)).to_have_count(1, timeout=8000)
    _get_marker_locator(page).first.click(force=True)

    popup = page.locator(".leaflet-popup-content").first
    popup.wait_for(state="visible", timeout=5000)
    popup_text = popup.inner_text()
    assert "மயிலாப்பூர்" in popup_text or "Mylapore" in popup_text or "पानी" in popup_text
    assert dialogs == [], f"Unexpected XSS dialog triggered: {dialogs}"
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f11_05_empty_database_renders_map_without_error(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    goto_page(page, f"{fe.url}/map")
    wait_for_leaflet_ready(page)
    expect(_get_marker_locator(page)).to_have_count(0, timeout=5000)
    expect(page.locator("body")).to_contain_text(
        re.compile(r"no\s+complaints|0\s+complaints|empty|no\s+reports|none", re.IGNORECASE),
        use_inner_text=True,
        timeout=5000,
    )
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f11_06_backend_error_shows_graceful_error_ui(
    closed_port_url: str, page_with_errors
) -> None:
    page, errors, _ = page_with_errors
    fe = start_frontend(closed_port_url)
    try:
        goto_page(page, f"{fe.url}/map")
        expect(page.locator("body")).to_contain_text(
            re.compile(r"error|failed|unable|offline|unavailable|could not|fetch|network", re.IGNORECASE),
            use_inner_text=True,
            timeout=10000,
        )
        assert errors == []
    finally:
        fe.stop()
