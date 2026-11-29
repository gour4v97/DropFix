from __future__ import annotations

import re

import httpx
import pytest
from playwright.sync_api import expect

from helpers.db_inspect import count_rows
from helpers.ui import auth_headers, goto_page, login_browser


def _create_complaint(client: httpx.Client, *, lat: float = 13.08, lng: float = 80.27) -> int:
    res = client.post(
        "/complaints",
        json={
            "category": "leaking_pipe",
            "description": "Community verification edge case pipe leak",
            "language": "en",
            "lat": lat,
            "lng": lng,
            "landmark": "Egmore",
            "landmark_en": "Egmore",
            "confidence": 0.9,
            "urgency": "medium",
            "confirmed": True,
        },
    )
    assert res.status_code == 201
    return int(res.json()["id"])


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.api
@pytest.mark.browser
def test_t2_f13_01_duplicate_confirm_vote_returns_409_conflict(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    be = full_stack_empty["backend"]
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors

    with httpx.Client(base_url=be.url, timeout=10.0) as client:
        hdrs = auth_headers(be.url, "citizen@dropfix.demo", "citizen123")
        cid_api = _create_complaint(client, lat=13.01, lng=80.21)
        first = client.post(
            f"/complaints/{cid_api}/verify", json={"user_id": "citizen_1", "vote": "confirm"}, headers=hdrs
        )
        assert first.status_code == 200
        assert first.json()["verification_count"] == 1

        dup = client.post(
            f"/complaints/{cid_api}/verify", json={"user_id": "citizen_1", "vote": "confirm"}, headers=hdrs
        )
        assert dup.status_code == 409

        detail = client.get(f"/complaints/{cid_api}").json()
        assert detail["verification_count"] == 1
        assert detail["status"] == "submitted"

        cid_ui = _create_complaint(client, lat=13.09, lng=80.28)

    goto_page(page, f"{fe.url}/verify")
    login_browser(page, be.url, "citizen@dropfix.demo", "citizen123")
    card = page.locator("div.rounded-xl").filter(has_text=re.compile(r"Leaking Pipe", re.IGNORECASE)).last
    confirm_btn = card.get_by_role("button", name=re.compile(r"\bconfirm\b", re.IGNORECASE)).first
    expect(confirm_btn).to_be_visible(timeout=8000)

    with page.expect_response(
        lambda r: f"/complaints/{cid_ui}/verify" in r.url and r.status == 200, timeout=8000
    ):
        confirm_btn.click()

    if confirm_btn.is_enabled():
        with page.expect_response(
            lambda r: f"/complaints/{cid_ui}/verify" in r.url, timeout=8000
        ) as second_res:
            confirm_btn.click()
        assert second_res.value.status == 409
        expect(card).to_contain_text(
            re.compile(r"already|duplicate|409", re.IGNORECASE),
            use_inner_text=True,
            timeout=5000,
        )
    assert errors == []


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f13_02_confirm_followed_by_incorrect_same_user_returns_409(
    api_empty: httpx.Client,
) -> None:
    cid = _create_complaint(api_empty)
    hdrs = auth_headers(str(api_empty.base_url), "citizen@dropfix.demo", "citizen123")

    r1 = api_empty.post(
        f"/complaints/{cid}/verify", json={"user_id": "citizen_1", "vote": "confirm"}, headers=hdrs
    )
    assert r1.status_code == 200
    assert r1.json()["verification_count"] == 1

    r2 = api_empty.post(
        f"/complaints/{cid}/verify", json={"user_id": "citizen_1", "vote": "incorrect"}, headers=hdrs
    )
    assert r2.status_code == 409

    detail = api_empty.get(f"/complaints/{cid}").json()
    assert detail["verification_count"] == 1
    assert detail["status"] == "submitted"


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f13_03_incorrect_vote_does_not_increment_and_enforces_one_vote_per_user(
    api_empty: httpx.Client,
) -> None:
    cid = _create_complaint(api_empty)
    hdrs = auth_headers(str(api_empty.base_url), "citizen@dropfix.demo", "citizen123")

    r1 = api_empty.post(
        f"/complaints/{cid}/verify", json={"user_id": "citizen_1", "vote": "incorrect"}, headers=hdrs
    )
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["verification_count"] == 0
    assert body1["status"] == "submitted"
    assert body1["promoted"] is False

    r2 = api_empty.post(
        f"/complaints/{cid}/verify", json={"user_id": "citizen_1", "vote": "confirm"}, headers=hdrs
    )
    assert r2.status_code == 409

    detail = api_empty.get(f"/complaints/{cid}").json()
    assert detail["verification_count"] == 0
    assert detail["status"] == "submitted"


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f13_04_two_confirms_and_one_incorrect_stay_submitted_then_third_confirm_promotes(
    api_empty: httpx.Client,
) -> None:
    cid = _create_complaint(api_empty)
    base = str(api_empty.base_url)

    c1 = api_empty.post(f"/complaints/{cid}/verify", json={"user_id": "citizen_1", "vote": "confirm"}, headers=auth_headers(base, "citizen@dropfix.demo", "citizen123"))
    c2 = api_empty.post(f"/complaints/{cid}/verify", json={"user_id": "citizen_2", "vote": "confirm"}, headers=auth_headers(base, "c2@dropfix.demo", "secret123", "C2"))
    c3 = api_empty.post(f"/complaints/{cid}/verify", json={"user_id": "citizen_3", "vote": "incorrect"}, headers=auth_headers(base, "c3@dropfix.demo", "secret123", "C3"))
    assert c1.status_code == 200 and c2.status_code == 200 and c3.status_code == 200
    assert c3.json()["verification_count"] == 2
    assert c3.json()["status"] == "submitted"
    assert c3.json()["promoted"] is False

    c4 = api_empty.post(f"/complaints/{cid}/verify", json={"user_id": "citizen_4", "vote": "confirm"}, headers=auth_headers(base, "c4@dropfix.demo", "secret123", "C4"))
    assert c4.status_code == 200
    body4 = c4.json()
    assert body4["verification_count"] == 3
    assert body4["status"] == "verified"
    assert body4["promoted"] is True

    detail = api_empty.get(f"/complaints/{cid}").json()
    assert detail["status"] == "verified"
    assert any(h["status"] == "verified" for h in detail["status_history"])


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f13_05_fourth_confirm_on_verified_does_not_duplicate_status_history(
    api_empty: httpx.Client,
) -> None:
    cid = _create_complaint(api_empty)
    base = str(api_empty.base_url)

    for email, pw, name in (
        ("citizen@dropfix.demo", "citizen123", None),
        ("c2@dropfix.demo", "secret123", "C2"),
        ("c3@dropfix.demo", "secret123", "C3"),
    ):
        r = api_empty.post(f"/complaints/{cid}/verify", json={"user_id": "u", "vote": "confirm"}, headers=auth_headers(base, email, pw, name))
        assert r.status_code == 200

    fourth = api_empty.post(
        f"/complaints/{cid}/verify", json={"user_id": "citizen_4", "vote": "confirm"},
        headers=auth_headers(base, "c4@dropfix.demo", "secret123", "C4"),
    )
    assert fourth.status_code == 200
    body4 = fourth.json()
    assert body4["verification_count"] == 4
    assert body4["status"] == "verified"
    assert body4["promoted"] is False

    detail = api_empty.get(f"/complaints/{cid}").json()
    verified_entries = [h for h in detail["status_history"] if h["status"] == "verified"]
    assert len(verified_entries) == 1, f"Duplicate verified history rows: {detail['status_history']}"


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f13_06_verify_nonexistent_complaint_returns_404(api_empty: httpx.Client) -> None:
    res = api_empty.post(
        "/complaints/999999/verify",
        json={"user_id": "citizen_1", "vote": "confirm"},
        headers=auth_headers(str(api_empty.base_url), "citizen@dropfix.demo", "citizen123"),
    )
    assert res.status_code == 404


@pytest.mark.m4
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f13_07_verify_invalid_vote_or_blank_user_id_returns_422(backend_empty) -> None:
    handle, db_path = backend_empty
    with httpx.Client(base_url=handle.url, timeout=10.0) as client:
        hdrs = auth_headers(handle.url, "citizen@dropfix.demo", "citizen123")
        cid = _create_complaint(client)
        for bad_payload in (
            {"user_id": "", "vote": "confirm"},
            {"user_id": "   ", "vote": "confirm"},
            {"user_id": "citizen_1", "vote": "maybe"},
        ):
            res = client.post(f"/complaints/{cid}/verify", json=bad_payload, headers=hdrs)
            assert res.status_code == 422, (
                f"Expected 422 for {bad_payload}, got {res.status_code}: {res.text}"
            )
    assert count_rows(db_path, "verifications") == 0
