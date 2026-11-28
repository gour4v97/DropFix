from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from helpers.servers import FRONTEND_DIR
from helpers.ui import click_mic_button, goto_page, select_language


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.repo
def test_t1_f5_01_use_speech_contract_and_langs_import() -> None:
    hook_path = FRONTEND_DIR / "src" / "hooks" / "useSpeech.ts"
    assert hook_path.is_file(), f"Missing {hook_path}"
    src = hook_path.read_text(encoding="utf-8")
    assert "LANGS" in src
    for token in ["transcript", "confidence", "listening", "supported", "error", "start", "stop", "reset"]:
        assert token in src, f"Expected '{token}' in useSpeech.ts"


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f5_02_unshimmed_headless_mic_click_does_not_crash(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/report")
    click_mic_button(page)
    page.wait_for_timeout(300)
    assert errors == [], f"Uncaught pageerror on mic click: {errors}"
    assert len(page.locator("#root").inner_text().strip()) > 0


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f5_03_speech_recognition_uses_exact_langs_stt_codes(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        window.__recordedLangs = [];
        class FakeSpeechRecognition {
            constructor() {
                this.lang = '';
                this.interimResults = false;
                this.continuous = false;
                this.onstart = null;
                this.onresult = null;
                this.onerror = null;
                this.onend = null;
            }
            start() {
                window.__recordedLangs.push(this.lang);
                if (this.onstart) this.onstart();
            }
            stop() {
                if (this.onend) this.onend();
            }
            abort() {
                if (this.onend) this.onend();
            }
        }
        window.SpeechRecognition = FakeSpeechRecognition;
        window.webkitSpeechRecognition = FakeSpeechRecognition;
        """
    )

    goto_page(page, f"{fe.url}/report")
    for code in ("en", "ta", "hi"):
        select_language(page, code)
        click_mic_button(page)
        page.wait_for_function(
            f"window.__recordedLangs.length >= {('en', 'ta', 'hi').index(code) + 1}",
            timeout=5000,
        )
        # Stop listening if toggle button still active
        stop_btn = page.get_by_role(
            "button",
            name=re.compile(
                r"stop|listening|tap\s*to\s*stop|நிறுத்த|கேட்கிறது|रोक|सुन",
                re.IGNORECASE,
            ),
        )
        if stop_btn.count() > 0 and stop_btn.first.is_visible():
            stop_btn.first.click()
            page.wait_for_timeout(100)
        else:
            pressed_btns = page.locator("button[aria-pressed='true']")
            for idx in range(pressed_btns.count()):
                pbtn = pressed_btns.nth(idx)
                label = (pbtn.inner_text() or "") + " " + (pbtn.get_attribute("aria-label") or "")
                if pbtn.is_visible() and re.search(
                    r"mic|speak|voice|record|talk|listen|stop|பேச|மைக்|குரல்|बोल|माइक|आवाज़|सुन",
                    label,
                    re.IGNORECASE,
                ):
                    pbtn.click()
                    page.wait_for_timeout(100)
                    break

    recorded = page.evaluate("window.__recordedLangs")
    assert recorded[:3] == ["en-IN", "ta-IN", "hi-IN"], f"Unexpected STT langs: {recorded}"
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f5_04_speech_recognition_emits_transcript_and_transitions_listening(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        class FakeSpeechRecognition {
            constructor() {
                this.lang = '';
                this.onstart = null;
                this.onresult = null;
                this.onend = null;
            }
            start() {
                if (this.onstart) this.onstart();
                setTimeout(() => {
                    if (this.onresult) {
                        const result = [{ transcript: 'Leaking pipe near Adyar', confidence: 0.91 }];
                        result.isFinal = true;
                        this.onresult({ resultIndex: 0, results: [result] });
                    }
                    if (this.onend) this.onend();
                }, 250);
            }
            stop() { if (this.onend) this.onend(); }
            abort() { if (this.onend) this.onend(); }
        }
        window.SpeechRecognition = FakeSpeechRecognition;
        window.webkitSpeechRecognition = FakeSpeechRecognition;
        """
    )

    goto_page(page, f"{fe.url}/report")

    def _is_listening_ui_active() -> bool:
        return bool(
            page.evaluate(
                """() => {
                    const bodyText = document.body.innerText || '';
                    if (/listening|recording|tap\\s*to\\s*stop|கேட்கிறது|सुन/i.test(bodyText)) return true;
                    const pressedMic = Array.from(document.querySelectorAll("button[aria-pressed='true']")).some(btn => {
                        const label = (btn.innerText || '') + ' ' + (btn.getAttribute('aria-label') || '');
                        return /mic|speak|voice|record|talk|listen|stop|பேச|மைக்|குரல்|बोल|माइक|आवाज़|सुन/i.test(label);
                    });
                    if (pressedMic) return true;
                    return Array.from(document.querySelectorAll('*')).some(el => {
                        const cls = typeof el.className === 'string' ? el.className : '';
                        const aria = el.getAttribute('aria-label') || '';
                        return /listening|waveform|animate-pulse|animate-bounce/i.test(cls + ' ' + aria);
                    });
                }"""
            )
        )

    assert _is_listening_ui_active() is False
    click_mic_button(page)
    page.wait_for_timeout(60)
    assert _is_listening_ui_active() is True, "Expected listening UI indicator while recording"

    page.wait_for_function(
        """() => {
            const body = document.body.innerText || '';
            const vals = Array.from(document.querySelectorAll('textarea, input')).map(el => el.value).join(' ');
            return (body + ' ' + vals).includes('Leaking pipe near Adyar');
        }""",
        timeout=5000,
    )
    page.wait_for_timeout(100)
    assert _is_listening_ui_active() is False, "Expected listening UI indicator to clear after onend()"
    body = page.locator("body").inner_text()
    input_vals = page.evaluate(
        "Array.from(document.querySelectorAll('textarea, input')).map(el => el.value).join(' ')"
    )
    assert "Leaking pipe near Adyar" in f"{body} {input_vals}"
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f5_05_speech_reset_or_restart_clears_stale_transcript(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        window.__speechCall = 0;
        class FakeSpeechRecognition {
            constructor() {
                this.onstart = null;
                this.onresult = null;
                this.onend = null;
            }
            start() {
                window.__speechCall += 1;
                const txt = window.__speechCall === 1 ? 'First report text' : 'Second report text';
                if (this.onstart) this.onstart();
                setTimeout(() => {
                    if (this.onresult) {
                        const result = [{ transcript: txt, confidence: 0.9 }];
                        result.isFinal = true;
                        this.onresult({ resultIndex: 0, results: [result] });
                    }
                    if (this.onend) this.onend();
                }, 80);
            }
            stop() { if (this.onend) this.onend(); }
            abort() { if (this.onend) this.onend(); }
        }
        window.SpeechRecognition = FakeSpeechRecognition;
        window.webkitSpeechRecognition = FakeSpeechRecognition;
        """
    )

    goto_page(page, f"{fe.url}/report")
    click_mic_button(page)
    page.wait_for_function(
        """() => (document.body.innerText + ' ' + Array.from(document.querySelectorAll('textarea, input')).map(el => el.value).join(' ')).includes('First report text')""",
        timeout=5000,
    )

    reset_btn = page.get_by_role(
        "button", name=re.compile(r"reset|clear|மீட்டமை|அழி|रीसेट|साफ", re.IGNORECASE)
    )
    if reset_btn.count() > 0 and reset_btn.first.is_visible():
        reset_btn.first.click()
        page.wait_for_timeout(100)

    click_mic_button(page)
    page.wait_for_function(
        """() => (document.body.innerText + ' ' + Array.from(document.querySelectorAll('textarea, input')).map(el => el.value).join(' ')).includes('Second report text')""",
        timeout=5000,
    )

    combined = page.locator("body").inner_text() + " " + page.evaluate(
        "Array.from(document.querySelectorAll('textarea, input')).map(el => el.value).join(' ')"
    )
    assert "Second report text" in combined
    assert "First report text" not in combined
    assert errors == []
