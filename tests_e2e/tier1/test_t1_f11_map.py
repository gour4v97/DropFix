from __future__ import annotations

import re

import httpx
import pytest
from playwright.sync_api import expect

from helpers.db_inspect import count_rows
from helpers.ui import goto_page, wait_for_leaflet_ready


def _get_marker_locator(page):
    markers = page.locator(".leaflet-marker-icon, path.leaflet-interactive")
    return markers


@pytest.mark.m4
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f11_01_get_complaints_returns_seeded_and_supports_sort(
    api_seeded: httpx.Client,
) -> None:
    res_prio = api_seeded.get("/complaints", params={"sort": "priority"})
    assert res_prio.status_code == 200
    prio_list = res_prio.json()
    assert len(prio_list) == 20
    scores = [float(c["priority_score"]) for c in prio_list]
    assert scores == sorted(scores, reverse=True)

    res_newest = api_seeded.get("/complaints", params={"sort": "newest"})
    assert res_newest.status_code == 200
    newest_list = res_newest.json()
    assert len(newest_list) == 20
    dates = [c["created_at"] for c in newest_list]
    assert dates == sorted(dates, reverse=True)


@pytest.mark.m4
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f11_02_map_page_renders_leaflet_markers_and_legend(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/map")
    wait_for_leaflet_ready(page)

    markers = _get_marker_locator(page)
    expect(markers).to_have_count(20, timeout=8000)
    body = page.locator("body").inner_text()
    assert "Forwarded (simulated)" in body
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f11_03_map_category_filter_updates_visible_markers(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    be = full_stack_seeded["backend"]
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors

    expected_count = len(httpx.get(f"{be.url}/complaints", params={"category": "leaking_pipe"}, timeout=5.0).json())
    assert expected_count > 0

    goto_page(page, f"{fe.url}/map")
    wait_for_leaflet_ready(page)
    expect(_get_marker_locator(page)).to_have_count(20, timeout=8000)

    cat_select = page.locator("select").filter(has_text=re.compile(r"leaking|pipe", re.IGNORECASE)).first
    if cat_select.count() > 0:
        cat_select.select_option("leaking_pipe")
    else:
        page.get_by_role("button", name=re.compile(r"leaking\s*pipe", re.IGNORECASE)).first.click()

    expect(_get_marker_locator(page)).to_have_count(expected_count, timeout=8000)
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f11_04_map_status_filter_labels_forwarded_simulated_and_filters(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    be = full_stack_seeded["backend"]
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors

    expected_count = len(
        httpx.get(f"{be.url}/complaints", params={"status": "forwarded_simulated"}, timeout=5.0).json()
    )
    assert expected_count > 0

    goto_page(page, f"{fe.url}/map")
    wait_for_leaflet_ready(page)
    expect(_get_marker_locator(page)).to_have_count(20, timeout=8000)

    status_select = page.locator("select").filter(has_text="Forwarded (simulated)").first
    if status_select.count() > 0:
        status_select.select_option("forwarded_simulated")
    else:
        status_btn = page.get_by_role(
            "button", name=re.compile(r"Forwarded\s*\(simulated\)", re.IGNORECASE)
        ).first
        expect(status_btn).to_be_visible(timeout=5000)
        status_btn.click()

    expect(_get_marker_locator(page)).to_have_count(expected_count, timeout=8000)
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f11_05_map_marker_popup_links_to_complaint_detail(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_seeded["frontend"]
    db_path = full_stack_seeded["db_path"]
    page, errors, _ = page_with_errors
    assert count_rows(db_path, "complaints") == 20

    goto_page(page, f"{fe.url}/map")
    wait_for_leaflet_ready(page)
    expect(_get_marker_locator(page).first).to_be_visible(timeout=8000)

    _get_marker_locator(page).first.click(force=True)
    popup = page.locator(".leaflet-popup-content").first
    popup.wait_for(state="visible", timeout=5000)

    link = popup.locator("a[href*='/complaint/']").first
    assert link.count() > 0
    href = link.get_attribute("href") or ""
    assert re.search(r"/complaint/\d+", href)
    link.click()
    page.wait_for_timeout(400)
    assert re.search(r"/complaint/\d+", page.url)
    assert errors == []
