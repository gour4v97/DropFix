from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from helpers.ui import (
    find_report_text_input,
    find_tts_button,
    goto_page,
    select_language,
)


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f6_01_missing_speech_synthesis_renders_fallback_without_errors(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        try { delete window.speechSynthesis; } catch {}
        try { delete Window.prototype.speechSynthesis; } catch {}
        """
    )

    goto_page(page, f"{fe.url}/report")
    expect(page.locator("body")).to_contain_text(
        re.compile(r"No .* speech voice installed|showing text fallback", re.IGNORECASE),
        use_inner_text=True,
        timeout=5000,
    )
    tts_btn = find_tts_button(page)
    assert tts_btn is not None
    tts_btn.click()

    expect(page.locator("body")).to_contain_text(
        re.compile(r"Please describe the water leak", re.IGNORECASE),
        use_inner_text=True,
        timeout=5000,
    )
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f6_02_empty_voices_without_voiceschanged_shows_text_fallback_across_locales(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        const synth = {
            getVoices() { return []; },
            speak() {},
            cancel() {},
            addEventListener() {},
            removeEventListener() {},
        };
        Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true });
        """
    )

    goto_page(page, f"{fe.url}/report")
    for lang_code, expected_re in [
        ("en", r"Please describe the water leak"),
        ("ta", r"[\u0B80-\u0BFF]"),
        ("hi", r"[\u0900-\u097F]"),
    ]:
        select_language(page, lang_code)
        tts_btn = find_tts_button(page)
        assert tts_btn is not None
        tts_btn.click()
        expect(page.locator("body")).to_contain_text(
            re.compile(expected_re),
            use_inner_text=True,
            timeout=5000,
        )

    assert errors == []


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f6_03_stalled_onend_keeps_text_fallback_visible_and_allows_cancel(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        window.__speakCalls = 0;
        window.__cancelCalls = 0;
        window.SpeechSynthesisUtterance = function(text) {
            this.text = text;
            this.lang = '';
            this.voice = null;
            this.onstart = null;
            this.onend = null;
            this.onerror = null;
        };
        const synth = {
            getVoices() { return [{ name: 'Eng IN', lang: 'en-IN', localService: true }]; },
            speak(utt) {
                window.__speakCalls += 1;
                if (utt.onstart) utt.onstart();
                // Intentionally never invoke utt.onend (headless Chromium quirk)
            },
            cancel() { window.__cancelCalls += 1; },
            addEventListener() {},
            removeEventListener() {},
        };
        Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true });
        """
    )

    goto_page(page, f"{fe.url}/report")
    tts_btn = find_tts_button(page)
    assert tts_btn is not None
    tts_btn.click()
    page.wait_for_function("window.__speakCalls === 1", timeout=5000)

    # Text fallback is shown immediately even when onend never fires
    expect(page.locator("body")).to_contain_text(
        re.compile(r"Please describe the water leak", re.IGNORECASE),
        use_inner_text=True,
        timeout=5000,
    )
    # Stop button resets speaking state cleanly and flow stays unblocked
    stop_btn = page.get_by_role("button", name=re.compile(r"Stop voice", re.IGNORECASE)).first
    expect(stop_btn).to_be_visible(timeout=5000)
    stop_btn.click()
    page.wait_for_function("window.__cancelCalls >= 1", timeout=5000)
    expect(page.get_by_role("button", name=re.compile(r"Play voice prompt", re.IGNORECASE)).first).to_be_visible(
        timeout=5000
    )
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f6_04_utterance_onerror_resets_speaking_and_preserves_text_fallback(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        window.__speakCalls = 0;
        window.SpeechSynthesisUtterance = function(text) {
            this.text = text;
            this.lang = '';
            this.voice = null;
            this.onstart = null;
            this.onend = null;
            this.onerror = null;
        };
        const synth = {
            getVoices() { return [{ name: 'Eng IN', lang: 'en-IN', localService: true }]; },
            speak(utt) {
                window.__speakCalls += 1;
                setTimeout(() => { if (utt.onerror) utt.onerror(new Event('error')); }, 15);
            },
            cancel() {},
            addEventListener() {},
            removeEventListener() {},
        };
        Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true });
        """
    )

    goto_page(page, f"{fe.url}/report")
    tts_btn = find_tts_button(page)
    assert tts_btn is not None
    tts_btn.click()
    page.wait_for_function("window.__speakCalls === 1", timeout=5000)

    expect(page.get_by_role("button", name=re.compile(r"Play voice prompt", re.IGNORECASE)).first).to_be_visible(
        timeout=5000
    )
    expect(page.locator("body")).to_contain_text(
        re.compile(r"Please describe the water leak", re.IGNORECASE),
        use_inner_text=True,
        timeout=5000,
    )
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f6_05_whitespace_submit_does_not_invoke_tts_or_render_blank_fallback(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        window.__spokenTexts = [];
        window.SpeechSynthesisUtterance = function(text) {
            this.text = text;
            this.lang = '';
            this.voice = null;
            this.onend = null;
            this.onerror = null;
        };
        const synth = {
            getVoices() { return [{ name: 'Eng IN', lang: 'en-IN', localService: true }]; },
            speak(utt) { window.__spokenTexts.push(utt.text); if (utt.onend) utt.onend(); },
            cancel() {},
            addEventListener() {},
            removeEventListener() {},
        };
        Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true });
        """
    )

    goto_page(page, f"{fe.url}/report")
    inp = find_report_text_input(page)
    inp.fill("   \t  ")
    page.get_by_role("button", name=re.compile(r"Analyze Report", re.IGNORECASE)).first.click()
    expect(page.locator("body")).to_contain_text(
        re.compile(r"Please speak or type a description", re.IGNORECASE),
        use_inner_text=True,
        timeout=5000,
    )

    assert page.evaluate("window.__spokenTexts") == []
    body_text = page.locator("body").inner_text()
    assert "Voice / Text Prompt:" not in body_text
    assert errors == []
