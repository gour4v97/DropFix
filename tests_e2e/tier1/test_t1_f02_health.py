from __future__ import annotations

from pathlib import Path
import re

import httpx
import pytest
from playwright.sync_api import expect

from helpers.servers import run_seed, start_backend
from helpers.ui import goto_page


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f2_01_health_returns_expected_json_schema(api_empty: httpx.Client) -> None:
    res = api_empty.get("/health")
    assert res.status_code == 200
    assert "application/json" in res.headers.get("content-type", "")
    data = res.json()
    assert data["status"] == "ok"
    assert data["database"] == "ok"
    assert isinstance(data["demo_mode"], bool)
    assert isinstance(data["complaints_count"], int)


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f2_02_health_counts_zero_then_twenty_after_seed(empty_db_path: Path) -> None:
    handle = start_backend(empty_db_path, demo_mode=True, llm_api_key="")
    try:
        before = httpx.get(f"{handle.url}/health", timeout=5.0)
        assert before.status_code == 200
        assert before.json()["complaints_count"] == 0

        seed_res = run_seed(empty_db_path)
        assert seed_res.returncode == 0, seed_res.stderr

        after = httpx.get(f"{handle.url}/health", timeout=5.0)
        assert after.status_code == 200
        assert after.json()["complaints_count"] == 20
    finally:
        handle.stop()


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f2_03_health_reflects_demo_mode_true(api_empty: httpx.Client) -> None:
    res = api_empty.get("/health")
    assert res.status_code == 200
    assert res.json()["demo_mode"] is True


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f2_04_frontend_calls_real_health_endpoint_and_displays_ok(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors
    health_responses: list[int] = []
    page.on(
        "response",
        lambda resp: health_responses.append(resp.status)
        if resp.url.rstrip("/").endswith("/health")
        else None,
    )

    goto_page(page, f"{fe.url}/")
    expect(page.locator("body")).to_contain_text(
        re.compile(r"\bok\b|healthy|unreachable|failed|error", re.IGNORECASE),
        use_inner_text=True,
        timeout=8000,
    )
    assert 200 in health_responses, f"Expected real GET /health -> 200, got {health_responses}"
    body_text = page.locator("body").inner_text()
    assert re.search(r"\bok\b|healthy", body_text, re.IGNORECASE)
    assert errors == []


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f2_05_frontend_displays_seeded_complaint_count_20(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/")
    expect(page.locator("body")).to_contain_text(
        re.compile(r"\b20\b|unreachable|failed|error", re.IGNORECASE),
        use_inner_text=True,
        timeout=8000,
    )
    body_text = page.locator("body").inner_text()
    assert re.search(r"\b20\b", body_text), f"Expected seeded count 20 in UI, got:\n{body_text}"
    assert errors == []
