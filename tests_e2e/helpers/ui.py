from __future__ import annotations

import re
import httpx
from playwright.sync_api import Locator, Page, expect

TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]")
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

LANG_LABELS = {
    "en": re.compile(r"English", re.IGNORECASE),
    "ta": re.compile(r"தமிழ்"),
    "hi": re.compile(r"हिन्दी"),
}

_TTS_INCLUDE_RE = re.compile(
    r"tts|read\s*aloud|read\s*back|play|speak\s*prompt|கேள்|படிக்க|सुनें|पढ़",
    re.IGNORECASE,
)
_MIC_EXCLUDE_RE = re.compile(r"mic|record|ஒலிவாங்கி|மைக்|माइक", re.IGNORECASE)
_LOCATION_CONTINUE_RE = re.compile(
    r"continue|next|set\s*location|proceed|தொடர்|அடுத்து|இடம்\s*அமை|आगे|अगला|स्थान",
    re.IGNORECASE,
)
_GPS_BTN_RE = re.compile(
    r"gps|current\s*location|my\s*gps|இருப்பிடம்|लोकेशन|स्थान",
    re.IGNORECASE,
)


def goto_page(page: Page, url: str, ready_selector: str = "#root", timeout: int = 10000):
    resp = page.goto(url, wait_until="domcontentloaded")
    page.locator(ready_selector).wait_for(state="visible", timeout=timeout)
    expect(page.locator("#root")).not_to_have_text(re.compile(r"^\s*$"), timeout=timeout)
    return resp


def find_tts_button(page: Page) -> Locator | None:
    candidates = page.get_by_role("button", name=_TTS_INCLUDE_RE)
    for idx in range(candidates.count()):
        btn = candidates.nth(idx)
        if not btn.is_visible():
            continue
        label = (btn.inner_text() or "") + " " + (btn.get_attribute("aria-label") or "")
        if _MIC_EXCLUDE_RE.search(label):
            continue
        return btn
    return None


def select_language(page: Page, lang: str) -> None:
    pattern = LANG_LABELS[lang]
    btn = page.get_by_role("button", name=pattern).first
    if btn.count() > 0:
        btn.click()
        return
    select = page.locator("select").filter(has_text=pattern).first
    if select.count() > 0:
        select.select_option(lang)
        return
    page.get_by_text(pattern).first.click()


def find_report_text_input(page: Page) -> Locator:
    textarea = page.locator("textarea").first
    if textarea.count() > 0 and textarea.is_visible():
        return textarea
    text_input = page.locator(
        "input[type='text'], input:not([type]), [role='textbox']"
    ).first
    return text_input


def click_mic_button(page: Page) -> Locator:
    mic = page.get_by_role(
        "button",
        name=re.compile(
            r"mic|speak|voice|record|talk|listen|stop|பேச|மைக்|குரல்|बोल|माइक|आवाज़|सुन",
            re.IGNORECASE,
        ),
    ).first
    if mic.count() == 0:
        mic = page.locator("button[aria-label*='mic' i], button[aria-label*='speak' i]").first
    mic.click()
    return mic


def click_analyze_or_submit_text(page: Page) -> None:
    btn = page.get_by_role(
        "button",
        name=re.compile(
            r"analyze|extract|submit|send|continue|next|பகுப்பாய்|சமர்ப்பி|அனுப்பு|विश्लेषण|जमा|भेज|आगे",
            re.IGNORECASE,
        ),
    ).first
    btn.click()


def advance_to_location_step(page: Page, timeout: int = 10000) -> None:
    map_loc = page.locator(".leaflet-container").first
    gps_loc = page.get_by_role("button", name=_GPS_BTN_RE).first
    cont_btn = page.get_by_role("button", name=_LOCATION_CONTINUE_RE).first

    expect(map_loc.or_(gps_loc).or_(cont_btn).first).to_be_visible(timeout=timeout)
    if (map_loc.count() > 0 and map_loc.is_visible()) or (
        gps_loc.count() > 0 and gps_loc.is_visible()
    ):
        return

    if cont_btn.count() > 0 and cont_btn.is_visible() and cont_btn.is_enabled():
        cont_btn.click()

    expect(map_loc.or_(gps_loc).first).to_be_visible(timeout=timeout)


def click_leaflet_map(page: Page, offset_x: int = 120, offset_y: int = 120) -> None:
    map_el = page.locator(".leaflet-container").first
    map_el.wait_for(state="visible", timeout=10000)
    box = map_el.bounding_box()
    assert box is not None and box["width"] > 0 and box["height"] > 0
    page.mouse.click(box["x"] + offset_x, box["y"] + offset_y)


def get_auth_token(base_url: str, email: str, password: str, name: str | None = None) -> str:
    r = httpx.post(f"{base_url}/auth/login", json={"email": email, "password": password}, timeout=5.0)
    if r.status_code == 401 and name:
        r = httpx.post(
            f"{base_url}/auth/register",
            json={"name": name, "email": email, "password": password},
            timeout=5.0,
        )
    r.raise_for_status()
    return r.json()["token"]


def auth_headers(base_url: str, email: str = "admin@dropfix.demo", password: str = "admin123", name: str | None = None) -> dict[str, str]:
    return {"Authorization": f"Bearer {get_auth_token(base_url, email, password, name)}"}


def login_browser(page: Page, base_url: str, email: str = "admin@dropfix.demo", password: str = "admin123", name: str | None = None) -> None:
    token = get_auth_token(base_url, email, password, name)
    page.evaluate("t => localStorage.setItem('dropfix_token', t)", token)


def wait_for_leaflet_ready(page: Page) -> Locator:
    map_el = page.locator(".leaflet-container").first
    map_el.wait_for(state="visible", timeout=10000)
    box = map_el.bounding_box()
    assert box is not None and box["width"] > 50 and box["height"] > 50
    return map_el
