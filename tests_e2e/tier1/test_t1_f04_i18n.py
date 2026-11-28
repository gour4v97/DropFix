from __future__ import annotations

import json
import re

import pytest
from playwright.sync_api import expect

from helpers.servers import FRONTEND_DIR
from helpers.ui import goto_page

I18N_DIR = FRONTEND_DIR / "src" / "i18n"


def _flatten_keys(obj: dict, prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for key, val in obj.items():
        path = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(val, dict):
            flat.update(_flatten_keys(val, path))
        else:
            flat[path] = str(val)
    return flat


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.repo
def test_t1_f4_01_langs_ts_exports_exact_single_source_config() -> None:
    langs_text = (I18N_DIR / "langs.ts").read_text(encoding="utf-8")
    assert "export const LANGS" in langs_text
    assert re.search(r'en\s*:\s*\{\s*label\s*:\s*"English"\s*,\s*stt\s*:\s*"en-IN"\s*\}', langs_text)
    assert re.search(r'ta\s*:\s*\{\s*label\s*:\s*"தமிழ்"\s*,\s*stt\s*:\s*"ta-IN"\s*\}', langs_text)
    assert re.search(r'hi\s*:\s*\{\s*label\s*:\s*"हिन्दी"\s*,\s*stt\s*:\s*"hi-IN"\s*\}', langs_text)


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.repo
def test_t1_f4_02_i18n_json_files_have_exact_key_parity() -> None:
    bundles = {
        code: _flatten_keys(json.loads((I18N_DIR / f"{code}.json").read_text(encoding="utf-8")))
        for code in ("en", "ta", "hi")
    }
    assert set(bundles["en"].keys()) == set(bundles["ta"].keys())
    assert set(bundles["en"].keys()) == set(bundles["hi"].keys())
    assert len(bundles["en"]) > 0


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.repo
def test_t1_f4_03_i18n_values_non_empty_with_tamil_and_devanagari_scripts() -> None:
    en_flat = _flatten_keys(json.loads((I18N_DIR / "en.json").read_text(encoding="utf-8")))
    ta_flat = _flatten_keys(json.loads((I18N_DIR / "ta.json").read_text(encoding="utf-8")))
    hi_flat = _flatten_keys(json.loads((I18N_DIR / "hi.json").read_text(encoding="utf-8")))

    for flat in (en_flat, ta_flat, hi_flat):
        for key, val in flat.items():
            assert val.strip() != "", f"Empty translation for key {key}"

    assert re.search(r"[\u0B80-\u0BFF]", " ".join(ta_flat.values()))
    assert re.search(r"[\u0900-\u097F]", " ".join(hi_flat.values()))


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.repo
def test_t1_f4_04_i18n_domain_categories_statuses_and_forwarded_simulated_label() -> None:
    required_concepts = [
        "leaking_pipe",
        "overflowing_tank",
        "broken_tap",
        "other_water",
        "submitted",
        "verified",
        "forwarded_simulated",
        "acknowledged",
        "resolved",
    ]
    for code in ("en", "ta", "hi"):
        flat = _flatten_keys(json.loads((I18N_DIR / f"{code}.json").read_text(encoding="utf-8")))
        keys_joined = " ".join(flat.keys())
        for concept in required_concepts:
            assert concept in keys_joined, f"Missing concept '{concept}' in {code}.json"

        sim_vals = [v for k, v in flat.items() if "forwarded_simulated" in k]
        assert sim_vals, f"No forwarded_simulated label in {code}.json"
        assert all("Forwarded (simulated)" in v for v in sim_vals), (
            f"{code}.json must label forwarded_simulated as 'Forwarded (simulated)', got {sim_vals}"
        )


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f4_05_i18n_helper_translates_and_interpolates_across_locales(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/")

    for lang_btn, script_re in [
        ("தமிழ்", r"[\u0B80-\u0BFF]"),
        ("हिन्दी", r"[\u0900-\u097F]"),
        ("English", r"\b(Home|Report|Backend|Health|Status)\b"),
    ]:
        btn = page.get_by_role("button", name=re.compile(lang_btn)).first
        expect(btn).to_be_visible(timeout=5000)
        btn.click()
        expect(page.locator("body")).to_contain_text(
            re.compile(script_re), use_inner_text=True, timeout=5000
        )
        body = page.locator("body").inner_text()
        assert re.search(script_re, body), f"Expected {lang_btn} localized UI text, got:\n{body}"
        assert "{{" not in body and "}}" not in body

    assert errors == []
