from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from helpers.servers import FRONTEND_DIR
from helpers.ui import (
    TAMIL_RE,
    click_analyze_or_submit_text,
    find_report_text_input,
    find_tts_button,
    goto_page,
    select_language,
)


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.repo
def test_t1_f6_01_use_tts_contract_and_voiceschanged_handling() -> None:
    hook_path = FRONTEND_DIR / "src" / "hooks" / "useTTS.ts"
    assert hook_path.is_file(), f"Missing {hook_path}"
    src = hook_path.read_text(encoding="utf-8")
    assert "useTTS" in src
    assert "LANGS" in src
    assert "speechSynthesis" in src
    assert "voiceschanged" in src
    assert "speak" in src


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f6_02_unshimmed_windows_missing_ta_voice_shows_text_fallback(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/report")
    select_language(page, "ta")
    expect(page.locator("body")).to_contain_text(TAMIL_RE, timeout=5000)

    baseline_lines = {
        line.strip() for line in page.locator("body").inner_text().splitlines() if line.strip()
    }
    submitted_text = "குழாய் உடைந்து தண்ணீர் ஒழுகுகிறது"

    tts_btn = find_tts_button(page)
    entered_extract_branch = False
    if tts_btn is not None:
        tts_btn.click()
        page.wait_for_timeout(300)
    else:
        entered_extract_branch = True
        inp = find_report_text_input(page)
        inp.fill(submitted_text)
        with page.expect_response(
            lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
        ):
            click_analyze_or_submit_text(page)
        page.wait_for_timeout(300)
        tts_after = find_tts_button(page)
        if tts_after is not None:
            tts_after.click()
            page.wait_for_timeout(300)

    after_lines = [
        line.strip() for line in page.locator("body").inner_text().splitlines() if line.strip()
    ]
    new_tamil_lines = [
        line
        for line in after_lines
        if line not in baseline_lines and TAMIL_RE.search(line) and line != submitted_text
    ]
    fallback_els = page.locator(
        "[role='status'], [role='alert'], [aria-live], [data-testid*='tts' i], [class*='tts' i], [class*='fallback' i]"
    )
    has_status_tamil = any(
        el.is_visible() and TAMIL_RE.search(el.inner_text()) for el in fallback_els.all()
    )
    tamil_speech_banner_re = re.compile(
        r"குரல்|உரை\s*செய்தி|சாதனத்தில்|வழிகாட்டி|படிக்க|fallback|voice|speech",
        re.IGNORECASE,
    )
    has_tamil_tts_banner = any(tamil_speech_banner_re.search(line) for line in new_tamil_lines)
    if entered_extract_branch:
        assert has_status_tamil or has_tamil_tts_banner, (
            "Expected Tamil TTS status/fallback banner after extraction, "
            f"new_lines={new_tamil_lines}"
        )
    else:
        assert new_tamil_lines or has_status_tamil, (
            "Expected new Tamil TTS fallback/spoken text distinct from static UI labels, "
            f"new_lines={new_tamil_lines}"
        )
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f6_03_voiceschanged_event_populates_tamil_voice_and_speaks(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        window.__spoken = [];
        window.__voicesReady = false;
        window.__ttsListeners = [];
        window.SpeechSynthesisUtterance = function(text) {
            this.text = text;
            this.lang = '';
            this.voice = null;
            this.onend = null;
            this.onerror = null;
        };
        const synth = {
            getVoices() {
                if (!window.__voicesReady) return [];
                return [
                    { name: 'Eng IN', lang: 'en-IN', localService: true },
                    { name: 'Tamil IN', lang: 'ta-IN', localService: true },
                    { name: 'Hindi IN', lang: 'hi-IN', localService: true },
                ];
            },
            speak(utt) {
                window.__spoken.push({ text: utt.text, lang: utt.lang, voiceLang: utt.voice ? utt.voice.lang : null });
                setTimeout(() => { if (utt.onend) utt.onend(); }, 50);
            },
            cancel() {},
            addEventListener(evt, fn) { if (evt === 'voiceschanged') window.__ttsListeners.push(fn); },
            removeEventListener() {},
        };
        Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true });
        setTimeout(() => {
            window.__voicesReady = true;
            window.__ttsListeners.forEach(fn => fn());
        }, 150);
        """
    )

    goto_page(page, f"{fe.url}/report")
    page.wait_for_function("window.__voicesReady === true", timeout=5000)
    select_language(page, "ta")

    inp = find_report_text_input(page)
    inp.fill("குழாய் உடைந்து தண்ணீர் ஒழுகுகிறது")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ):
        click_analyze_or_submit_text(page)
    page.wait_for_timeout(300)

    if len(page.evaluate("window.__spoken")) == 0:
        tts_btn = find_tts_button(page)
        if tts_btn is not None:
            tts_btn.click()
            page.wait_for_function("window.__spoken.length >= 1", timeout=5000)

    spoken = page.evaluate("window.__spoken")
    assert len(spoken) >= 1, "Expected speechSynthesis.speak() to be called"
    assert any(
        item["voiceLang"] == "ta-IN" or item["lang"] == "ta-IN" for item in spoken
    ), f"Expected ta-IN voice selection, got {spoken}"
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f6_04_synchronous_voices_pick_hindi_voice_immediately(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        window.__spoken = [];
        window.SpeechSynthesisUtterance = function(text) {
            this.text = text;
            this.lang = '';
            this.voice = null;
            this.onend = null;
            this.onerror = null;
        };
        const synth = {
            getVoices() {
                return [
                    { name: 'Eng IN', lang: 'en-IN', localService: true },
                    { name: 'Hindi IN', lang: 'hi-IN', localService: true },
                ];
            },
            speak(utt) {
                window.__spoken.push({ text: utt.text, lang: utt.lang, voiceLang: utt.voice ? utt.voice.lang : null });
                setTimeout(() => { if (utt.onend) utt.onend(); }, 30);
            },
            cancel() {},
            addEventListener() {},
            removeEventListener() {},
        };
        Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true });
        """
    )

    goto_page(page, f"{fe.url}/report")
    select_language(page, "hi")
    inp = find_report_text_input(page)
    inp.fill("पाइप से पानी बह रहा है")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ):
        click_analyze_or_submit_text(page)
    page.wait_for_timeout(300)

    if len(page.evaluate("window.__spoken")) == 0:
        tts_btn = find_tts_button(page)
        if tts_btn is not None:
            tts_btn.click()
            page.wait_for_function("window.__spoken.length >= 1", timeout=5000)

    spoken = page.evaluate("window.__spoken")
    assert len(spoken) >= 1, "Expected speechSynthesis.speak() to be called"
    assert any(
        item["voiceLang"] == "hi-IN" or item["lang"] == "hi-IN" for item in spoken
    ), f"Expected hi-IN voice selection, got {spoken}"
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f6_05_tts_cancels_prior_utterance_before_new_speak(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        window.__cancelCount = 0;
        window.__speakCount = 0;
        window.SpeechSynthesisUtterance = function(text) {
            this.text = text;
            this.lang = '';
            this.voice = null;
            this.onend = null;
            this.onerror = null;
        };
        const synth = {
            getVoices() { return [{ name: 'Eng IN', lang: 'en-IN', localService: true }]; },
            speak(utt) {
                window.__speakCount += 1;
                setTimeout(() => { if (utt.onend) utt.onend(); }, 30);
            },
            cancel() { window.__cancelCount += 1; },
            addEventListener() {},
            removeEventListener() {},
        };
        Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true });
        """
    )

    goto_page(page, f"{fe.url}/report")
    # Trigger first speak() on input step via TTS button if present before Analyze transitions steps
    tts_btn = find_tts_button(page)
    if tts_btn is not None:
        tts_btn.click()
        page.wait_for_function("window.__speakCount >= 1", timeout=5000)
        # Allow mock utterance onend (~30ms) to finish if needed, then trigger second speak via Analyze
        page.wait_for_timeout(60)

    inp = find_report_text_input(page)
    inp.fill("Burst water pipe near Adyar Signal")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ):
        click_analyze_or_submit_text(page)
    page.wait_for_timeout(300)

    if page.evaluate("window.__speakCount") == 0:
        tts_after = find_tts_button(page)
        if tts_after is not None:
            tts_after.click()
            page.wait_for_function("window.__speakCount >= 1", timeout=5000)

    if page.evaluate("window.__speakCount") < 2:
        tts_btn2 = find_tts_button(page)
        if tts_btn2 is not None and tts_btn2.is_enabled():
            tts_btn2.click()
        else:
            inp2 = find_report_text_input(page)
            if inp2.count() > 0 and inp2.is_visible() and inp2.is_enabled():
                inp2.fill("Broken tap near Marina Beach")
                with page.expect_response(
                    lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
                ):
                    click_analyze_or_submit_text(page)
            else:
                reset_btn = page.get_by_role(
                    "button",
                    name=re.compile(r"reset|clear|new|edit|correct\s*it|மீட்டமை|रीसेट", re.IGNORECASE),
                ).first
                if reset_btn.count() > 0 and reset_btn.is_visible():
                    reset_btn.click()
                    page.wait_for_timeout(200)
                    find_report_text_input(page).fill("Broken tap near Marina Beach")
                    with page.expect_response(
                        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
                    ):
                        click_analyze_or_submit_text(page)

    page.wait_for_function("window.__speakCount >= 2", timeout=5000)
    counts = page.evaluate("({ speak: window.__speakCount, cancel: window.__cancelCount })")
    assert counts["speak"] >= 2
    assert counts["cancel"] >= 1
    assert errors == []
