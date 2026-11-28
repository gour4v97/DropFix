from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import time

import httpx
import pytest
from playwright.sync_api import expect

from helpers.servers import start_backend, start_frontend
from helpers.ui import goto_page


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f2_01_health_ignores_benign_query_params(api_empty: httpx.Client) -> None:
    res = api_empty.get("/health?check=1")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["database"] == "ok"
    assert isinstance(data["demo_mode"], bool)
    assert isinstance(data["complaints_count"], int)


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f2_02_health_rejects_non_get_methods(api_empty: httpx.Client) -> None:
    for method in ("POST", "PUT", "DELETE"):
        res = api_empty.request(method, "/health")
        assert res.status_code == 405, f"Expected 405 for {method} /health, got {res.status_code}"


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f2_03_corrupt_database_never_reports_database_ok(tmp_path: Path) -> None:
    corrupt_db = tmp_path / "corrupt.db"
    corrupt_db.write_bytes(b"NOT A VALID SQLITE DATABASE HEADER" * 16)

    handle = start_backend(corrupt_db, demo_mode=True, llm_api_key="", wait_healthy=False)
    try:
        deadline = time.monotonic() + 8.0
        observed_failure = False
        while time.monotonic() < deadline:
            if handle.proc.poll() is not None:
                assert handle.proc.returncode != 0
                observed_failure = True
                break
            try:
                res = httpx.get(f"{handle.url}/health", timeout=1.5)
                if res.status_code != 200:
                    observed_failure = True
                    break
                payload = res.json()
                assert payload.get("database") != "ok", f"Corrupt DB falsely reported ok: {payload}"
                observed_failure = True
                break
            except httpx.HTTPError:
                time.sleep(0.2)

        assert observed_failure, "Backend neither exited with error nor reported unhealthy on corrupt DB"
    finally:
        handle.stop()


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f2_04_frontend_displays_error_when_backend_unreachable(
    closed_port_url: str, page_with_errors
) -> None:
    fe = start_frontend(closed_port_url)
    page, errors, _ = page_with_errors
    try:
        goto_page(page, f"{fe.url}/")
        expect(page.locator("body")).to_contain_text(
            re.compile(r"unreachable|failed|error", re.IGNORECASE),
            use_inner_text=True,
            timeout=10000,
        )
        body = page.locator("body").inner_text()
        assert not re.search(r"Status\s*\n?\s*ok\b", body, re.IGNORECASE), (
            f"Unreachable backend must not display fake ok status:\n{body}"
        )
        assert errors == [], f"Uncaught pageerrors when backend unreachable: {errors}"
    finally:
        fe.stop()


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f2_05_health_handles_20_concurrent_requests(backend_seeded) -> None:
    handle, _ = backend_seeded

    def _fetch(_: int) -> tuple[int, dict]:
        res = httpx.get(f"{handle.url}/health", timeout=5.0)
        return res.status_code, res.json()

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(_fetch, range(20)))

    assert len(results) == 20
    for status_code, data in results:
        assert status_code == 200
        assert data["status"] == "ok"
        assert data["database"] == "ok"
        assert data["complaints_count"] == 20
