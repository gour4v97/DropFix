from __future__ import annotations

import re

import httpx
import pytest
from playwright.sync_api import expect

from helpers.ui import auth_headers, goto_page, login_browser


def _select_demo_voter(page, user_id: str) -> None:
    user_select = page.locator("select").filter(has_text=user_id).first
    if user_select.count() > 0:
        user_select.select_option(user_id)
        return
    user_btn = page.get_by_role(
        "button", name=re.compile(rf"\b{re.escape(user_id)}\b", re.IGNORECASE)
    ).first
    expect(user_btn).to_be_visible(timeout=5000)
    user_btn.click()


@pytest.mark.m4
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f13_01_verify_page_lists_unverified_with_confirm_and_incorrect(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/verify")

    confirm_btns = page.get_by_role("button", name=re.compile(r"\bconfirm\b|சரி|पुष्टि", re.IGNORECASE))
    incorrect_btns = page.get_by_role(
        "button", name=re.compile(r"\bincorrect\b|தவறு|गलत", re.IGNORECASE)
    )
    expect(confirm_btns.first).to_be_visible(timeout=8000)
    assert confirm_btns.count() >= 1
    assert incorrect_btns.count() >= 1
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f13_02_single_confirm_increments_count_without_premature_promotion(
    api_empty: httpx.Client,
) -> None:
    created = api_empty.post(
        "/complaints",
        json={
            "category": "leaking_pipe",
            "description": "Verify single confirm test",
            "language": "en",
            "lat": 13.08,
            "lng": 80.27,
            "landmark": "Egmore",
            "landmark_en": "Egmore",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
    ).json()
    cid = created["id"]

    res = api_empty.post(
        f"/complaints/{cid}/verify",
        json={"user_id": "citizen_1", "vote": "confirm"},
        headers=auth_headers(str(api_empty.base_url), "citizen@dropfix.demo", "citizen123"),
    )
    assert res.status_code == 200
    body = res.json()
    assert body["id"] == cid
    assert body["verification_count"] == 1
    assert body["status"] == "submitted"
    assert body["promoted"] is False


@pytest.mark.m4
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f13_03_three_distinct_confirms_promote_to_verified_and_write_history(
    api_empty: httpx.Client,
) -> None:
    created = api_empty.post(
        "/complaints",
        json={
            "category": "broken_tap",
            "description": "Verify promotion at 3 confirms",
            "language": "en",
            "lat": 13.05,
            "lng": 80.25,
            "landmark": "Royapettah",
            "landmark_en": "Royapettah",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
    ).json()
    cid = created["id"]

    voters = [
        ("citizen@dropfix.demo", "citizen123", None),
        ("c2@dropfix.demo", "secret123", "Citizen 2"),
        ("c3@dropfix.demo", "secret123", "Citizen 3"),
    ]
    for idx, (email, pw, name) in enumerate(voters, start=1):
        res = api_empty.post(
            f"/complaints/{cid}/verify",
            json={"user_id": f"citizen_{idx}", "vote": "confirm"},
            headers=auth_headers(str(api_empty.base_url), email, pw, name),
        )
        assert res.status_code == 200
        body = res.json()
        assert body["verification_count"] == idx
        if idx < 3:
            assert body["status"] == "submitted"
            assert body["promoted"] is False
        else:
            assert body["status"] == "verified"
            assert body["promoted"] is True

    detail = api_empty.get(f"/complaints/{cid}").json()
    assert detail["status"] == "verified"
    assert any(h["status"] == "verified" for h in detail["status_history"])


@pytest.mark.m4
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f13_04_demo_user_selector_switches_voter_identity_in_ui(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    cid = httpx.post(
        f"{be.url}/complaints",
        json={
            "category": "leaking_pipe",
            "description": "UI multi-user verification test",
            "language": "en",
            "lat": 13.06,
            "lng": 80.26,
            "landmark": "Triplicane",
            "landmark_en": "Triplicane",
            "confidence": 0.9,
            "urgency": "high",
            "confirmed": True,
        },
        timeout=5.0,
    ).json()["id"]

    goto_page(page, f"{fe.url}/verify")
    confirm_btn = page.get_by_role("button", name=re.compile(r"\bconfirm\b", re.IGNORECASE)).first
    expect(confirm_btn).to_be_visible(timeout=8000)

    login_browser(page, be.url, "citizen@dropfix.demo", "citizen123")
    _select_demo_voter(page, "citizen_1")
    with page.expect_response(
        lambda r: f"/complaints/{cid}/verify" in r.url and r.status == 200, timeout=8000
    ):
        confirm_btn.click()

    login_browser(page, be.url, "c2@dropfix.demo", "secret123", "Citizen 2")
    _select_demo_voter(page, "citizen_2")
    with page.expect_response(
        lambda r: f"/complaints/{cid}/verify" in r.url and r.status == 200, timeout=8000
    ):
        page.get_by_role("button", name=re.compile(r"\bconfirm\b", re.IGNORECASE)).first.click()

    detail = httpx.get(f"{be.url}/complaints/{cid}", timeout=5.0).json()
    assert detail["verification_count"] == 2
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f13_05_same_user_can_verify_different_complaints(
    api_empty: httpx.Client,
) -> None:
    c1 = api_empty.post(
        "/complaints",
        json={
            "category": "leaking_pipe",
            "description": "Complaint A",
            "language": "en",
            "lat": 13.01,
            "lng": 80.21,
            "landmark": "Adyar",
            "landmark_en": "Adyar",
            "confidence": 0.9,
            "urgency": "low",
            "confirmed": True,
        },
    ).json()["id"]
    c2 = api_empty.post(
        "/complaints",
        json={
            "category": "broken_tap",
            "description": "Complaint B",
            "language": "en",
            "lat": 13.10,
            "lng": 80.29,
            "landmark": "Perambur",
            "landmark_en": "Perambur",
            "confidence": 0.9,
            "urgency": "low",
            "confirmed": True,
        },
    ).json()["id"]

    hdrs = auth_headers(str(api_empty.base_url), "citizen@dropfix.demo", "citizen123")
    r1 = api_empty.post(f"/complaints/{c1}/verify", json={"user_id": "citizen_1", "vote": "confirm"}, headers=hdrs)
    r2 = api_empty.post(f"/complaints/{c2}/verify", json={"user_id": "citizen_1", "vote": "confirm"}, headers=hdrs)
    assert r1.status_code == 200
    assert r2.status_code == 200
