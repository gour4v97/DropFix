from __future__ import annotations

import re

import httpx
import pytest
from playwright.sync_api import expect

from helpers.ui import auth_headers, goto_page, login_browser


def _ensure_admin_role(page) -> None:
    admin_opt = page.locator("select").filter(has_text="admin_1").first
    if admin_opt.count() > 0:
        admin_opt.select_option("admin_1")
        page.wait_for_timeout(200)
        return
    admin_btn = page.get_by_role("button", name=re.compile(r"admin_1|admin\s*login", re.IGNORECASE))
    if admin_btn.count() > 0 and admin_btn.first.is_visible():
        admin_btn.first.click()
        page.wait_for_timeout(200)


@pytest.mark.m5
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f14_01_demo_login_role_switch_unlocks_admin_actions(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/admin")
    _ensure_admin_role(page)

    body = page.locator("body").inner_text()
    assert re.search(r"admin", body, re.IGNORECASE)
    action_buttons = page.locator("table button, table select")
    expect(action_buttons.first).to_be_visible(timeout=8000)
    assert action_buttons.count() >= 1
    assert errors == []


@pytest.mark.m5
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f14_02_kpi_cards_render_total_and_all_five_statuses(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    be = full_stack_seeded["backend"]
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors
    complaints = httpx.get(f"{be.url}/complaints", timeout=5.0).json()
    assert len(complaints) == 20

    goto_page(page, f"{fe.url}/admin")
    _ensure_admin_role(page)
    expect(page.locator("body")).to_contain_text("20", timeout=8000)
    body = page.locator("body").inner_text()
    assert "20" in body
    for label in ("Submitted", "Verified", "Forwarded (simulated)", "Acknowledged", "Resolved"):
        assert re.search(re.escape(label), body, re.IGNORECASE), f"Missing KPI label '{label}'"
    assert errors == []


@pytest.mark.m5
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f14_03_recharts_category_and_status_charts_render(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/admin")
    _ensure_admin_role(page)

    wrappers = page.locator(".recharts-wrapper")
    expect(wrappers.nth(1)).to_be_visible(timeout=8000)
    assert wrappers.count() >= 2, f"Expected >=2 Recharts wrappers, found {wrappers.count()}"
    for idx in range(2):
        box = wrappers.nth(idx).bounding_box()
        assert box is not None and box["width"] > 50 and box["height"] > 50
    assert "Forwarded (simulated)" in page.locator("body").inner_text()
    assert errors == []


@pytest.mark.m5
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f14_04_complaints_table_priority_sorted_and_filterable(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    be = full_stack_seeded["backend"]
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors

    prio_rows = httpx.get(f"{be.url}/complaints", params={"sort": "priority"}, timeout=5.0).json()
    top_id = str(prio_rows[0]["id"])

    goto_page(page, f"{fe.url}/admin")
    _ensure_admin_role(page)

    tbody_rows = page.locator("table tbody tr")
    expect(tbody_rows).to_have_count(20, timeout=8000)
    assert top_id in tbody_rows.first.inner_text()

    cat_select = page.locator("select").filter(has_text=re.compile(r"leaking|pipe", re.IGNORECASE)).first
    if cat_select.count() > 0:
        cat_select.select_option("leaking_pipe")
    else:
        cat_btn = page.get_by_role("button", name=re.compile(r"leaking\s*pipe", re.IGNORECASE)).first
        expect(cat_btn).to_be_visible(timeout=5000)
        cat_btn.click()

    expected_leaks = len([c for c in prio_rows if c["category"] == "leaking_pipe"])
    expect(tbody_rows).to_have_count(expected_leaks, timeout=8000)

    status_select = page.locator("select").filter(has_text="Forwarded (simulated)").first
    if status_select.count() > 0:
        status_select.select_option("forwarded_simulated")
    else:
        status_btn = page.get_by_role(
            "button", name=re.compile(r"Forwarded\s*\(simulated\)", re.IGNORECASE)
        ).first
        expect(status_btn).to_be_visible(timeout=5000)
        status_btn.click()

    expected_filtered = len(
        [
            c
            for c in prio_rows
            if c["category"] == "leaking_pipe" and c["status"] == "forwarded_simulated"
        ]
    )
    expect(tbody_rows).to_have_count(expected_filtered, timeout=8000)
    assert errors == []


@pytest.mark.m5
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f14_05_admin_status_transition_updates_db_and_ui(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    cid = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "leaking_pipe",
            "description": "Admin status transition test",
            "language": "en",
            "lat": 13.08,
            "lng": 80.27,
            "landmark": "Egmore",
            "landmark_en": "Egmore",
            "confidence": 0.95,
            "urgency": "high",
            "confirmed": True,
        },
        timeout=5.0,
    ).json()["id"]
    httpx.patch(
        f"{be.url}/complaints/{cid}/status",
        json={"status": "verified", "changed_by": "admin_1", "note": "Verified"},
        headers=auth_headers(be.url),
        timeout=5.0,
    )

    goto_page(page, f"{fe.url}/admin")
    login_browser(page, be.url)
    _ensure_admin_role(page)

    row = page.locator("table tbody tr").first
    expect(row).to_be_visible(timeout=8000)
    forward_btn = row.get_by_role("button", name=re.compile(r"forwarded", re.IGNORECASE))
    if forward_btn.count() > 0:
        with page.expect_response(
            lambda r: f"/complaints/{cid}/status" in r.url and r.status == 200, timeout=8000
        ):
            forward_btn.first.click()
    else:
        row_select = row.locator("select").first
        row_select.select_option("forwarded_simulated")
        with page.expect_response(
            lambda r: f"/complaints/{cid}/status" in r.url and r.status == 200, timeout=8000
        ):
            row.locator("button").first.click()

    expect(row).to_contain_text("Forwarded (simulated)", timeout=8000)
    detail = httpx.get(f"{be.url}/complaints/{cid}", timeout=5.0).json()
    assert detail["status"] == "forwarded_simulated"
    assert any(h["status"] == "forwarded_simulated" for h in detail["status_history"])
    assert "Forwarded (simulated)" in row.inner_text()
    assert errors == []


@pytest.mark.m5
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f14_06_full_admin_pipeline_progression_writes_status_history(
    api_empty: httpx.Client,
) -> None:
    cid = api_empty.post(
        "/complaints",
        json={
            "category": "overflowing_tank",
            "description": "Full pipeline progression",
            "language": "en",
            "lat": 13.04,
            "lng": 80.23,
            "landmark": "T. Nagar",
            "landmark_en": "T. Nagar",
            "confidence": 0.9,
            "urgency": "high",
            "confirmed": True,
        },
    ).json()["id"]

    hdrs = auth_headers(str(api_empty.base_url))
    for st in ("verified", "forwarded_simulated", "acknowledged", "resolved"):
        res = api_empty.patch(
            f"/complaints/{cid}/status",
            json={"status": st, "changed_by": "admin_1", "note": f"Moved to {st}"},
            headers=hdrs,
        )
        assert res.status_code == 200
        assert res.json()["status"] == st

    detail = api_empty.get(f"/complaints/{cid}").json()
    assert [h["status"] for h in detail["status_history"]] == [
        "submitted",
        "verified",
        "forwarded_simulated",
        "acknowledged",
        "resolved",
    ]
