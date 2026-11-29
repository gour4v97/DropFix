from __future__ import annotations

import re

import httpx
import pytest
from playwright.sync_api import expect

from helpers.db_inspect import STATUSES
from helpers.ui import auth_headers, goto_page


def _switch_to_admin(page) -> None:
    role_sel = page.locator("select").filter(has_text="admin_1").first
    if role_sel.count() > 0:
        role_sel.select_option("admin_1")
        page.wait_for_timeout(200)
        return
    admin_btn = page.get_by_role("button", name=re.compile(r"admin_1|enter\s*admin|admin\s*login", re.IGNORECASE)).first
    if admin_btn.count() > 0 and admin_btn.is_visible():
        admin_btn.click()
        page.wait_for_timeout(200)


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f14_01_citizen_role_restricted_from_admin_mutations_in_ui(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/admin")

    role_sel = page.locator("select").filter(has_text="citizen_1").first
    if role_sel.count() > 0:
        role_sel.select_option("citizen_1")
        page.wait_for_timeout(200)

    enabled_table_controls = [
        el
        for el in page.locator("table tbody button, table tbody select").all()
        if el.is_visible() and el.is_enabled()
    ]
    assert enabled_table_controls == [], (
        "Citizen role must not see enabled admin status mutation controls"
    )

    _switch_to_admin(page)
    admin_controls = page.locator("table tbody button, table tbody select")
    expect(admin_controls.first).to_be_visible(timeout=8000)
    assert any(el.is_enabled() for el in admin_controls.all())
    assert errors == []


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f14_02_patch_invalid_status_returns_422_and_preserves_db(
    api_seeded: httpx.Client,
) -> None:
    before = api_seeded.get("/complaints/1").json()
    res = api_seeded.patch(
        "/complaints/1/status",
        json={"status": "dispatched_to_govt", "changed_by": "admin_1", "note": "invalid"},
        headers=auth_headers(str(api_seeded.base_url)),
    )
    assert res.status_code == 422

    after = api_seeded.get("/complaints/1").json()
    assert after["status"] == before["status"]
    assert len(after["status_history"]) == len(before["status_history"])


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f14_03_patch_nonexistent_complaint_returns_404(api_empty: httpx.Client) -> None:
    res = api_empty.patch(
        "/complaints/999999/status",
        json={"status": "verified", "changed_by": "admin_1", "note": "missing"},
        headers=auth_headers(str(api_empty.base_url)),
    )
    assert res.status_code == 404


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.api
@pytest.mark.browser
def test_t2_f14_04_kpi_invariant_sum_of_5_statuses_equals_total_after_mutations(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    be = full_stack_seeded["backend"]
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors

    with httpx.Client(base_url=be.url, timeout=10.0) as client:
        created = client.post(
            "/complaints",
            json={
                "category": "other_water",
                "description": "Distant new complaint for KPI invariant",
                "language": "en",
                "lat": 12.9000,
                "lng": 80.1000,
                "landmark": "Tambaram Outer",
                "landmark_en": "Tambaram Outer",
                "confidence": 0.95,
                "urgency": "high",
                "confirmed": True,
            },
        )
        assert created.status_code == 201
        new_id = created.json()["id"]

        merged = client.post(
            "/complaints",
            json={
                "category": "other_water",
                "description": "Nearby duplicate for KPI invariant",
                "language": "en",
                "lat": 12.9001,
                "lng": 80.1001,
                "landmark": "Tambaram Outer",
                "landmark_en": "Tambaram Outer",
                "confidence": 0.9,
                "urgency": "medium",
                "confirmed": True,
            },
        )
        assert merged.status_code == 200 and merged.json()["merged"] is True

        hdrs = auth_headers(be.url)
        p1 = client.patch(
            f"/complaints/{new_id}/status",
            json={"status": "verified", "changed_by": "admin_1", "note": "Verify"},
            headers=hdrs,
        )
        assert p1.status_code == 200
        p2 = client.patch(
            f"/complaints/{new_id}/status",
            json={"status": "forwarded_simulated", "changed_by": "admin_1", "note": "Forward"},
            headers=hdrs,
        )
        assert p2.status_code == 200

        all_rows = client.get("/complaints").json()

    status_counts = {st: sum(1 for row in all_rows if row["status"] == st) for st in STATUSES}
    total = len(all_rows)
    assert total == 21
    assert sum(status_counts.values()) == total

    goto_page(page, f"{fe.url}/admin")
    _switch_to_admin(page)
    expect(page.locator("body")).to_contain_text("21", use_inner_text=True, timeout=8000)
    body = page.locator("body").inner_text()
    for cnt in status_counts.values():
        assert re.search(rf"\b{cnt}\b", body), f"Missing KPI count {cnt} on /admin"
    assert errors == []


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f14_05_forwarded_simulated_honesty_audit_across_admin_dom(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors

    goto_page(page, f"{fe.url}/admin")
    _switch_to_admin(page)
    expect(page.locator("body")).to_contain_text(
        "Forwarded (simulated)", use_inner_text=True, timeout=8000
    )

    body_text = page.locator("body").inner_text()
    option_texts = " ".join(page.locator("option").all_inner_texts())
    combined_lower = f"{body_text}\n{option_texts}".lower()

    assert "forwarded (simulated)" in combined_lower
    for forbidden in (
        "forwarded to government",
        "sent to government",
        "dispatched to municipality",
        "forwarded to corporation",
        "submitted to government",
        "reached the government",
    ):
        assert forbidden not in combined_lower, f"Dishonest government claim in /admin: {forbidden}"
    assert errors == []


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f14_06_empty_filter_combination_renders_empty_table_message(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    r = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "leaking_pipe",
            "description": "Single submitted pipe leak",
            "language": "en",
            "lat": 13.08,
            "lng": 80.27,
            "landmark": "Egmore",
            "landmark_en": "Egmore",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
        timeout=5.0,
    )
    assert r.status_code == 201

    goto_page(page, f"{fe.url}/admin")
    _switch_to_admin(page)
    expect(page.locator("table thead")).to_be_visible(timeout=8000)

    cat_sel = page.locator("select").filter(has_text=re.compile(r"broken\s*tap", re.IGNORECASE)).first
    cat_sel.select_option("broken_tap")
    status_sel = page.locator("select").filter(has_text=re.compile(r"resolved", re.IGNORECASE)).first
    status_sel.select_option("resolved")

    expect(page.locator("table thead")).to_be_visible(timeout=5000)
    expect(page.locator(".recharts-wrapper").nth(1)).to_be_visible(timeout=5000)
    expect(page.locator("body")).to_contain_text(
        re.compile(
            r"no\s+(?:matching\s+)?complaints|no\s+results|empty|no\s+records|none\s+found",
            re.IGNORECASE,
        ),
        use_inner_text=True,
        timeout=5000,
    )
    assert errors == []


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f14_07_priority_tie_breaking_and_table_stability_on_equal_scores(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors
    console_errors: list[str] = []
    page.on(
        "console",
        lambda msg: console_errors.append(msg.text)
        if msg.type in {"error", "warning"} and "key" in msg.text.lower()
        else None,
    )

    ids: list[int] = []
    for idx in (1, 2):
        res = httpx.post(
            f"{be.url}/complaints",
            json={
                "category": "broken_tap",
                "description": f"Equal priority tie complaint {idx}",
                "language": "en",
                "lat": 13.02 + idx * 0.03,
                "lng": 80.22 + idx * 0.03,
                "landmark": f"Tie Landmark {idx}",
                "landmark_en": f"Tie Landmark {idx}",
                "confidence": 0.9,
                "urgency": "medium",
                "confirmed": True,
            },
            timeout=5.0,
        )
        assert res.status_code == 201
        assert float(res.json()["priority_score"]) == pytest.approx(5.0, abs=0.01)
        ids.append(int(res.json()["id"]))

    goto_page(page, f"{fe.url}/admin")
    _switch_to_admin(page)
    rows = page.locator("table tbody tr")
    expect(rows).to_have_count(2, timeout=8000)
    all_text = "\n".join(rows.all_inner_texts())
    for cid in ids:
        assert str(cid) in all_text
    assert console_errors == [], f"Console key warnings detected: {console_errors}"
    assert errors == []
