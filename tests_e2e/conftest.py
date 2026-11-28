from __future__ import annotations

import os
from pathlib import Path
from typing import Iterator

import httpx
from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright
import pytest

from helpers.servers import (
    LIVE_DB_PATH,
    ServerHandle,
    get_free_port,
    run_seed,
    snapshot_file_state,
    start_backend,
    start_frontend,
)


@pytest.fixture(scope="session", autouse=True)
def guard_live_dropfix_db() -> Iterator[None]:
    """Ensure the live developer backend/dropfix.db is never created or altered by E2E runs."""
    before = snapshot_file_state(LIVE_DB_PATH)
    yield
    after = snapshot_file_state(LIVE_DB_PATH)
    assert after == before, (
        f"Live database {LIVE_DB_PATH} was modified during E2E run! "
        f"before={before}, after={after}"
    )


def _launch_playwright_browser(pw) -> Browser:
    headless = os.getenv("E2E_HEADLESS", "1").strip() != "0"
    explicit = os.getenv("E2E_BROWSER_CHANNEL", "").strip()
    candidates = [explicit] if explicit else ["chrome", "msedge", None]
    last_error: Exception | None = None
    for channel in candidates:
        try:
            if channel:
                return pw.chromium.launch(channel=channel, headless=headless)
            return pw.chromium.launch(headless=headless)
        except Exception as exc:  # noqa: BLE001
            last_error = exc
    raise RuntimeError(f"Could not launch Playwright browser ({candidates}): {last_error}")


@pytest.fixture(scope="session")
def pw_browser() -> Iterator[Browser]:
    with sync_playwright() as pw:
        browser = _launch_playwright_browser(pw)
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture()
def empty_db_path(tmp_path: Path) -> Path:
    return tmp_path / "empty_dropfix.db"


@pytest.fixture()
def seeded_db_path(tmp_path: Path) -> Path:
    db_path = tmp_path / "seeded_dropfix.db"
    res = run_seed(db_path)
    assert res.returncode == 0, f"seed.py failed: {res.stderr}\n{res.stdout}"
    return db_path


@pytest.fixture()
def backend_empty(empty_db_path: Path) -> Iterator[tuple[ServerHandle, Path]]:
    handle = start_backend(empty_db_path, demo_mode=True, llm_api_key="")
    try:
        yield handle, empty_db_path
    finally:
        handle.stop()


@pytest.fixture()
def backend_seeded(seeded_db_path: Path) -> Iterator[tuple[ServerHandle, Path]]:
    handle = start_backend(seeded_db_path, demo_mode=True, llm_api_key="")
    try:
        yield handle, seeded_db_path
    finally:
        handle.stop()


@pytest.fixture()
def full_stack_empty(empty_db_path: Path) -> Iterator[dict[str, object]]:
    be = start_backend(empty_db_path, demo_mode=True, llm_api_key="")
    fe = None
    try:
        fe = start_frontend(be.url)
        yield {"backend": be, "frontend": fe, "db_path": empty_db_path}
    finally:
        if fe is not None:
            fe.stop()
        be.stop()


@pytest.fixture()
def full_stack_seeded(seeded_db_path: Path) -> Iterator[dict[str, object]]:
    be = start_backend(seeded_db_path, demo_mode=True, llm_api_key="")
    fe = None
    try:
        fe = start_frontend(be.url)
        yield {"backend": be, "frontend": fe, "db_path": seeded_db_path}
    finally:
        if fe is not None:
            fe.stop()
        be.stop()


@pytest.fixture()
def api_empty(backend_empty: tuple[ServerHandle, Path]) -> Iterator[httpx.Client]:
    handle, _ = backend_empty
    with httpx.Client(base_url=handle.url, timeout=10.0) as client:
        yield client


@pytest.fixture()
def api_seeded(backend_seeded: tuple[ServerHandle, Path]) -> Iterator[httpx.Client]:
    handle, _ = backend_seeded
    with httpx.Client(base_url=handle.url, timeout=10.0) as client:
        yield client


@pytest.fixture()
def page_with_errors(pw_browser: Browser) -> Iterator[tuple[Page, list[str], BrowserContext]]:
    context = pw_browser.new_context(viewport={"width": 1280, "height": 800})
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    try:
        yield page, errors, context
    finally:
        context.close()


@pytest.fixture()
def closed_port_url() -> str:
    return f"http://127.0.0.1:{get_free_port()}"
