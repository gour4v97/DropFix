from __future__ import annotations

import re

import httpx
import pytest
from playwright.sync_api import expect

from helpers.ui import auth_headers, goto_page


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f12_01_nonexistent_id_returns_404_and_renders_not_found_ui(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    api_res = httpx.get(f"{be.url}/complaints/999999", timeout=5.0)
    assert api_res.status_code == 404

    goto_page(page, f"{fe.url}/complaint/999999")
    expect(page.locator("body")).to_contain_text(
        re.compile(r"not\s+found|404|does\s+not\s+exist|unavailable", re.IGNORECASE),
        use_inner_text=True,
        timeout=8000,
    )
    back_link = page.locator("a[href='/map'], a[href='/']").first
    expect(back_link).to_be_visible(timeout=5000)
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f12_02_non_numeric_id_handled_cleanly(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    api_res = httpx.get(f"{be.url}/complaints/abc", timeout=5.0)
    assert api_res.status_code == 422

    goto_page(page, f"{fe.url}/complaint/abc")
    expect(page.locator("body")).to_contain_text(
        re.compile(r"not\s+found|invalid|error|404|422", re.IGNORECASE),
        use_inner_text=True,
        timeout=8000,
    )
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f12_03_zero_and_negative_id_rejected_and_handled(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    for bad_id in ("0", "-1"):
        api_res = httpx.get(f"{be.url}/complaints/{bad_id}", timeout=5.0)
        assert api_res.status_code in {404, 422}, f"Unexpected {api_res.status_code} for {bad_id}"

        goto_page(page, f"{fe.url}/complaint/{bad_id}")
        expect(page.locator("body")).to_contain_text(
            re.compile(r"not\s+found|invalid|error|404|422", re.IGNORECASE),
            use_inner_text=True,
            timeout=8000,
        )
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f12_04_empty_optional_fields_render_without_undefined_or_null(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    created = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "other_water",
            "description": "Water pooling without named landmark",
            "language": "en",
            "lat": 13.0827,
            "lng": 80.2707,
            "landmark": "",
            "landmark_en": "",
            "confidence": 0.9,
            "urgency": "low",
            "confirmed": True,
        },
        timeout=5.0,
    ).json()
    cid = created["id"]
    httpx.patch(
        f"{be.url}/complaints/{cid}/status",
        json={"status": "verified", "changed_by": "admin_1", "note": ""},
        headers=auth_headers(be.url),
        timeout=5.0,
    )

    goto_page(page, f"{fe.url}/complaint/{cid}")
    expect(page.locator("body")).to_contain_text(
        "Water pooling without named landmark", use_inner_text=True, timeout=8000
    )
    body = page.locator("body").inner_text()
    assert not re.search(r"\bundefined\b|\bnull\b", body, re.IGNORECASE), (
        f"Found undefined/null leak in detail page text: {body}"
    )
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f12_05_tamil_and_hindi_utf8_fields_preserved_roundtrip(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    ta_desc = "அடையாறு சாலையில் குழாய் உடைந்துள்ளது"
    ta_landmark = "அடையாறு"
    hi_desc = "टी नगर में नल टूट गया है"
    hi_landmark = "टी नगर"

    ta_res = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "leaking_pipe",
            "description": ta_desc,
            "language": "ta",
            "lat": 13.0067,
            "lng": 80.2572,
            "landmark": ta_landmark,
            "landmark_en": "Adyar",
            "confidence": 0.9,
            "urgency": "high",
            "confirmed": True,
        },
        timeout=5.0,
    ).json()

    hi_res = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "broken_tap",
            "description": hi_desc,
            "language": "hi",
            "lat": 13.0418,
            "lng": 80.2341,
            "landmark": hi_landmark,
            "landmark_en": "T. Nagar",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
        timeout=5.0,
    ).json()

    ta_get = httpx.get(f"{be.url}/complaints/{ta_res['id']}", timeout=5.0).json()
    assert ta_get["description"] == ta_desc
    assert ta_get["landmark"] == ta_landmark

    hi_get = httpx.get(f"{be.url}/complaints/{hi_res['id']}", timeout=5.0).json()
    assert hi_get["description"] == hi_desc
    assert hi_get["landmark"] == hi_landmark

    goto_page(page, f"{fe.url}/complaint/{ta_res['id']}")
    expect(page.locator("body")).to_contain_text(ta_desc, use_inner_text=True, timeout=8000)
    expect(page.locator("body")).to_contain_text(ta_landmark, use_inner_text=True, timeout=5000)

    goto_page(page, f"{fe.url}/complaint/{hi_res['id']}")
    expect(page.locator("body")).to_contain_text(hi_desc, use_inner_text=True, timeout=8000)
    expect(page.locator("body")).to_contain_text(hi_landmark, use_inner_text=True, timeout=5000)
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f12_06_rapid_status_updates_preserve_chronological_history_order(
    api_empty: httpx.Client,
) -> None:
    cid = api_empty.post(
        "/complaints",
        json={
            "category": "overflowing_tank",
            "description": "Rapid status transitions",
            "language": "en",
            "lat": 13.05,
            "lng": 80.25,
            "landmark": "Royapettah",
            "landmark_en": "Royapettah",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
    ).json()["id"]

    hdrs = auth_headers(str(api_empty.base_url))
    for st in ("verified", "forwarded_simulated", "acknowledged"):
        r = api_empty.patch(
            f"/complaints/{cid}/status",
            json={"status": st, "changed_by": "admin_1", "note": f"Step {st}"},
            headers=hdrs,
        )
        assert r.status_code == 200

    history = api_empty.get(f"/complaints/{cid}").json()["status_history"]
    assert [h["status"] for h in history] == [
        "submitted",
        "verified",
        "forwarded_simulated",
        "acknowledged",
    ]
    timestamps = [h["changed_at"] for h in history]
    assert timestamps == sorted(timestamps)
