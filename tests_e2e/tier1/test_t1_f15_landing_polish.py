from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from helpers.servers import FRONTEND_DIR
from helpers.ui import goto_page, select_language


@pytest.mark.m5
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f15_01_landing_page_renders_hero_ctas_disclaimer_and_health(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/")
    expect(page.locator("body")).to_contain_text(
        re.compile(r"\bok\b|healthy", re.IGNORECASE),
        use_inner_text=True,
        timeout=8000,
    )

    body = page.locator("body").inner_text()
    assert "DropFix" in body
    assert re.search(r"simulated|demo|not\s+sent\s+to\s+government|no\s+real\s+government", body, re.IGNORECASE)
    assert re.search(r"\bok\b|healthy", body, re.IGNORECASE)

    report_cta = page.locator("a[href='/report'], button").filter(
        has_text=re.compile(r"report|start|mic", re.IGNORECASE)
    ).first
    assert report_cta.is_visible()
    report_cta.click()
    expect(page).to_have_url(re.compile(r"/report/?$"), timeout=8000)
    assert errors == []


@pytest.mark.m5
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f15_02_visual_theme_light_bg_navy_text_gradients_and_rounded_cards(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/")

    styles = page.evaluate(
        """() => {
            const toRgba = (cssColor) => {
                const canvas = document.createElement('canvas');
                canvas.width = 1;
                canvas.height = 1;
                const ctx = canvas.getContext('2d');
                ctx.fillStyle = cssColor;
                ctx.fillRect(0, 0, 1, 1);
                return Array.from(ctx.getImageData(0, 0, 1, 1).data);
            };
            const rootWrap = document.querySelector('#root > div') || document.body;
            const bgCandidates = [
                getComputedStyle(document.body).backgroundColor,
                getComputedStyle(rootWrap).backgroundColor,
            ];
            const bg = bgCandidates.find(c => toRgba(c)[3] > 0) || bgCandidates[0];
            const color = getComputedStyle(document.body).color;
            const rounded = Array.from(document.querySelectorAll('section, div, article, a, button'))
                .some(el => parseFloat(getComputedStyle(el).borderRadius) > 0);
            const hasGradient = Array.from(document.querySelectorAll('*'))
                .some(el => {
                    const cls = typeof el.className === 'string' ? el.className : '';
                    const bgImg = getComputedStyle(el).backgroundImage;
                    return cls.includes('gradient') || (bgImg && bgImg.includes('gradient'));
                });
            return {
                bg,
                bgRgba: toRgba(bg),
                color,
                colorRgba: toRgba(color),
                rounded,
                hasGradient,
            };
        }"""
    )
    assert styles["rounded"] is True
    assert styles["hasGradient"] is True
    bg_r, bg_g, bg_b, bg_a = styles["bgRgba"]
    if bg_a > 0:
        assert not (bg_r == 0 and bg_g == 0 and bg_b == 0), f"Expected light background, got {styles['bg']}"
    r, g, b, a = styles["colorRgba"]
    assert a > 0, f"Expected opaque text color, got {styles['color']}"
    assert r < 80 and g < 80 and b >= r and b > 0, (
        f"Expected navy text color, got {styles['color']} (rgba={styles['colorRgba']})"
    )
    assert not (r == 0 and g == 0 and b == 0)
    if bg_a > 0:
        assert (r, g, b) != (bg_r, bg_g, bg_b)
    assert errors == []


@pytest.mark.m5
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f15_03_noto_sans_tamil_and_devanagari_fonts_declared_and_applied(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    index_html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    css_files = list((FRONTEND_DIR / "src").rglob("*.css"))
    combined_css = "\n".join(f.read_text(encoding="utf-8") for f in css_files) + "\n" + index_html
    assert "Noto Sans Tamil" in combined_css
    assert "Noto Sans Devanagari" in combined_css

    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/")
    select_language(page, "ta")
    font_ta = page.evaluate("getComputedStyle(document.body).fontFamily")
    select_language(page, "hi")
    font_hi = page.evaluate("getComputedStyle(document.body).fontFamily")
    assert "Noto Sans" in font_ta, f"Expected Noto Sans in computed Tamil fontFamily, got {font_ta}"
    assert "Noto Sans" in font_hi, f"Expected Noto Sans in computed Hindi fontFamily, got {font_hi}"
    assert errors == []


@pytest.mark.m5
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f15_04_mic_waveform_animation_toggles_with_listening_state(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, context = page_with_errors
    context.add_init_script(
        """
        class FakeSpeechRecognition {
            constructor() { this.onstart = null; this.onend = null; }
            start() { if (this.onstart) this.onstart(); }
            stop() { if (this.onend) this.onend(); }
            abort() { if (this.onend) this.onend(); }
        }
        window.SpeechRecognition = FakeSpeechRecognition;
        window.webkitSpeechRecognition = FakeSpeechRecognition;
        """
    )

    goto_page(page, f"{fe.url}/report")

    def _has_active_waveform() -> bool:
        return bool(
            page.evaluate(
                """() => {
                    return Array.from(document.querySelectorAll('*')).some(el => {
                        const cls = typeof el.className === 'string' ? el.className : '';
                        const anim = getComputedStyle(el).animationName;
                        const aria = el.getAttribute('aria-label') || '';
                        return (
                            (cls.includes('wave') || cls.includes('animate-') || aria.toLowerCase().includes('wave'))
                            && anim && anim !== 'none'
                        );
                    });
                }"""
            )
        )

    assert _has_active_waveform() is False
    mic = page.get_by_role(
        "button", name=re.compile(r"mic|speak|voice|record|talk|listen", re.IGNORECASE)
    ).first
    mic.click()
    page.wait_for_timeout(150)
    assert _has_active_waveform() is True

    stop_btn = page.get_by_role(
        "button", name=re.compile(r"stop|mic|listening|நிறுத்த|रोक", re.IGNORECASE)
    ).first
    stop_btn.click()
    page.wait_for_timeout(150)
    assert _has_active_waveform() is False
    assert errors == []


@pytest.mark.m5
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f15_05_navigation_bar_reaches_all_primary_routes(
    full_stack_seeded: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_seeded["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/")

    for route in ("/report", "/map", "/verify", "/admin", "/"):
        nav_link = page.locator(f"header nav a[href='{route}'], nav a[href='{route}']").first
        nav_link.click()
        expected_url = re.compile(r"^https?://[^/]+/?$") if route == "/" else re.compile(rf"{re.escape(route)}/?$")
        expect(page).to_have_url(expected_url, timeout=8000)
        expect(page.locator("main")).not_to_have_text(re.compile(r"^\s*$"), timeout=5000)
    assert errors == []
