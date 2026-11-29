from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from helpers.ui import (
    click_analyze_or_submit_text,
    click_mic_button,
    find_report_text_input,
    goto_page,
    select_language,
)


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f5_01_unsupported_speech_recognition_disables_mic_and_keeps_fallback_usable(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        try { delete window.SpeechRecognition; } catch {}
        try { delete window.webkitSpeechRecognition; } catch {}
        window.SpeechRecognition = undefined;
        window.webkitSpeechRecognition = undefined;
        window.MediaRecorder = undefined;
        """
    )

    goto_page(page, f"{fe.url}/report")
    mic = page.get_by_role(
        "button", name=re.compile(r"mic|speak|voice|record|talk|listen|Start speaking", re.IGNORECASE)
    ).first
    expect(mic).to_be_visible(timeout=5000)
    expect(mic).to_be_disabled(timeout=5000)
    expect(page.locator("body")).to_contain_text(
        re.compile(r"unavailable|not supported|use the text box", re.IGNORECASE),
        use_inner_text=True,
        timeout=5000,
    )

    inp = find_report_text_input(page)
    expect(inp).to_be_visible()
    expect(inp).to_be_enabled()
    inp.fill("Pipe leaking near Adyar depot")
    with page.expect_response(
        lambda r: "/nlp/extract" in r.url and r.status == 200, timeout=8000
    ):
        click_analyze_or_submit_text(page)

    expect(page.locator("body")).to_contain_text(
        re.compile(r"leaking[\s_]pipe|Leaking Pipe", re.IGNORECASE),
        use_inner_text=True,
        timeout=5000,
    )
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f5_02_speech_not_allowed_error_resets_listening_and_shows_error(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        class FakeSpeechRecognition {
            constructor() {
                this.lang = '';
                this.onresult = null;
                this.onerror = null;
                this.onend = null;
            }
            start() {
                setTimeout(() => {
                    if (this.onerror) this.onerror({ error: 'not-allowed' });
                }, 20);
            }
            stop() { if (this.onend) this.onend(); }
            abort() { if (this.onend) this.onend(); }
        }
        window.SpeechRecognition = FakeSpeechRecognition;
        window.webkitSpeechRecognition = FakeSpeechRecognition;
        window.MediaRecorder = undefined;
        """
    )

    goto_page(page, f"{fe.url}/report")
    mic = click_mic_button(page)
    expect(page.locator("body")).to_contain_text(
        re.compile(r"not-allowed", re.IGNORECASE),
        use_inner_text=True,
        timeout=5000,
    )
    expect(mic).to_have_attribute("aria-pressed", "false", timeout=5000)

    inp = find_report_text_input(page)
    expect(inp).to_be_enabled()
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f5_03_speech_network_and_no_speech_errors_reset_listening_cleanly(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        window.__errSeq = ['network', 'no-speech'];
        window.__errIdx = 0;
        class FakeSpeechRecognition {
            constructor() {
                this.lang = '';
                this.onresult = null;
                this.onerror = null;
                this.onend = null;
            }
            start() {
                const code = window.__errSeq[window.__errIdx] || 'no-speech';
                window.__errIdx += 1;
                setTimeout(() => {
                    if (this.onerror) this.onerror({ error: code });
                }, 20);
            }
            stop() { if (this.onend) this.onend(); }
            abort() { if (this.onend) this.onend(); }
        }
        window.SpeechRecognition = FakeSpeechRecognition;
        window.webkitSpeechRecognition = FakeSpeechRecognition;
        window.MediaRecorder = undefined;
        """
    )

    goto_page(page, f"{fe.url}/report")
    for expected_code in ("network", "no-speech"):
        mic = click_mic_button(page)
        expect(page.locator("body")).to_contain_text(
            re.compile(re.escape(expected_code), re.IGNORECASE),
            use_inner_text=True,
            timeout=5000,
        )
        expect(mic).to_have_attribute("aria-pressed", "false", timeout=5000)

    assert errors == []


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f5_04_switching_language_while_listening_aborts_active_recognition(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        window.__startCount = 0;
        window.__stopOrAbortCount = 0;
        class FakeSpeechRecognition {
            constructor() {
                this.lang = '';
                this.onresult = null;
                this.onerror = null;
                this.onend = null;
            }
            start() { window.__startCount += 1; }
            stop() { window.__stopOrAbortCount += 1; if (this.onend) this.onend(); }
            abort() { window.__stopOrAbortCount += 1; if (this.onend) this.onend(); }
        }
        window.SpeechRecognition = FakeSpeechRecognition;
        window.webkitSpeechRecognition = FakeSpeechRecognition;
        window.MediaRecorder = undefined;
        """
    )

    goto_page(page, f"{fe.url}/report")
    mic = click_mic_button(page)
    page.wait_for_function("window.__startCount === 1", timeout=5000)
    expect(mic).to_have_attribute("aria-pressed", "true", timeout=5000)

    select_language(page, "ta")
    page.wait_for_function("window.__stopOrAbortCount >= 1", timeout=5000)
    expect(mic).to_have_attribute("aria-pressed", "false", timeout=5000)
    assert page.evaluate("window.__startCount") == 1
    assert errors == []


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f5_05_navigating_away_while_listening_cleans_up_recognition_on_unmount(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        window.__startCount = 0;
        window.__stopOrAbortCount = 0;
        class FakeSpeechRecognition {
            constructor() {
                this.lang = '';
                this.onresult = null;
                this.onerror = null;
                this.onend = null;
            }
            start() { window.__startCount += 1; }
            stop() { window.__stopOrAbortCount += 1; }
            abort() { window.__stopOrAbortCount += 1; }
        }
        window.SpeechRecognition = FakeSpeechRecognition;
        window.webkitSpeechRecognition = FakeSpeechRecognition;
        window.MediaRecorder = undefined;
        """
    )

    goto_page(page, f"{fe.url}/report")
    mic = click_mic_button(page)
    page.wait_for_function("window.__startCount === 1", timeout=5000)
    expect(mic).to_have_attribute("aria-pressed", "true", timeout=5000)

    page.get_by_role("link", name=re.compile(r"^Home$", re.IGNORECASE)).first.click()
    expect(page.locator("body")).to_contain_text(
        re.compile(r"Backend Health", re.IGNORECASE),
        use_inner_text=True,
        timeout=5000,
    )
    page.wait_for_function("window.__stopOrAbortCount >= 1", timeout=5000)
    assert errors == []
