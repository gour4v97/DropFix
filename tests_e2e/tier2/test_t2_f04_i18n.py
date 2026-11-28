from __future__ import annotations

import json
import re
import subprocess

import pytest
from playwright.sync_api import expect

from helpers.servers import FRONTEND_DIR
from helpers.ui import goto_page, select_language

I18N_DIR = FRONTEND_DIR / "src" / "i18n"
PLACEHOLDER_RE = re.compile(r"\{\{(\w+)\}\}")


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
@pytest.mark.tier2
@pytest.mark.repo
def test_t2_f4_01_i18n_interpolation_placeholders_match_across_all_locales() -> None:
    bundles = {
        code: _flatten_keys(json.loads((I18N_DIR / f"{code}.json").read_text(encoding="utf-8")))
        for code in ("en", "ta", "hi")
    }
    for key, en_val in bundles["en"].items():
        en_vars = set(PLACEHOLDER_RE.findall(en_val))
        for code in ("ta", "hi"):
            locale_vars = set(PLACEHOLDER_RE.findall(bundles[code][key]))
            assert locale_vars == en_vars, (
                f"Placeholder mismatch for key '{key}' in {code}.json: "
                f"expected {en_vars}, got {locale_vars}"
            )


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.cli
def test_t2_f4_02_i18n_helper_falls_back_gracefully_for_missing_key_and_unknown_lang() -> None:
    vite_entry = (FRONTEND_DIR / "node_modules" / "vite" / "dist" / "node" / "index.js").as_uri()
    root_posix = FRONTEND_DIR.as_posix()
    script = (
        f"import {{ createServer }} from '{vite_entry}';"
        f"const srv = await createServer({{ root: '{root_posix}', server: {{ middlewareMode: true }}, appType: 'custom', logLevel: 'silent' }});"
        "try {"
        "  const mod = await srv.ssrLoadModule('/src/i18n/index.ts');"
        "  console.log(JSON.stringify({"
        "    missingEn: mod.t('en', 'nonexistent.key.xyz'),"
        "    unknownLangKnownKey: mod.t('fr', 'appName'),"
        "    unknownLangMissingKey: mod.t('fr', 'nonexistent.key.xyz')"
        "  }));"
        "} finally { await srv.close(); }"
    )
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=str(FRONTEND_DIR),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"i18n helper check failed:\n{proc.stderr}\n{proc.stdout}"
    data = json.loads(proc.stdout.strip().splitlines()[-1])
    assert data["missingEn"] == "nonexistent.key.xyz"
    assert data["unknownLangKnownKey"] == "DropFix"
    assert data["unknownLangMissingKey"] == "nonexistent.key.xyz"
    for val in data.values():
        assert isinstance(val, str) and val != "undefined" and "[object Object]" not in val


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.repo
def test_t2_f4_03_i18n_bundles_have_no_mojibake_todos_or_real_government_claims() -> None:
    forbidden_re = re.compile(
        r"(TODO|FIXME|\ufffd|sent\s+to\s+(?:the\s+)?government|dispatched\s+to\s+(?:the\s+)?municipality|submitted\s+to\s+(?:the\s+)?government)",
        re.IGNORECASE,
    )
    for code in ("en", "ta", "hi"):
        flat = _flatten_keys(json.loads((I18N_DIR / f"{code}.json").read_text(encoding="utf-8")))
        for key, val in flat.items():
            assert not forbidden_re.search(val), (
                f"Forbidden string in {code}.json[{key}]: {val}"
            )


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.repo
def test_t2_f4_04_bcp47_speech_codes_defined_only_in_langs_ts() -> None:
    src_dir = FRONTEND_DIR / "src"
    langs_file = (I18N_DIR / "langs.ts").resolve()
    bcp47_re = re.compile(r"""["'](en-IN|ta-IN|hi-IN)["']""")
    offenders: list[str] = []
    for path in list(src_dir.rglob("*.ts")) + list(src_dir.rglob("*.tsx")):
        if path.resolve() == langs_file:
            continue
        content = path.read_text(encoding="utf-8")
        if bcp47_re.search(content):
            offenders.append(str(path.relative_to(FRONTEND_DIR)))
    assert offenders == [], f"Hardcoded BCP-47 speech codes found outside langs.ts: {offenders}"


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.browser
def test_t2_f4_05_frontend_document_charset_utf8_and_zero_replacement_chars(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors
    goto_page(page, f"{fe.url}/")

    assert page.evaluate("document.characterSet") == "UTF-8"
    for lang_code in ("en", "ta", "hi"):
        select_language(page, lang_code)
        expect(page.locator("html")).to_have_attribute("lang", lang_code, timeout=3000)
        body_text = page.locator("body").inner_text()
        assert "\ufffd" not in body_text, f"Replacement char U+FFFD rendered for lang={lang_code}"

    assert errors == []
