from __future__ import annotations

import httpx
import pytest

from helpers.servers import start_backend


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f8_01_nlp_extract_rejects_empty_and_whitespace_text(api_empty: httpx.Client) -> None:
    for payload in (
        {"text": "", "lang": "en"},
        {"text": "   \n\t ", "lang": "ta"},
    ):
        res = api_empty.post("/nlp/extract", json=payload)
        assert res.status_code == 422, f"Expected 422 for {payload}, got {res.status_code}: {res.text}"


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f8_02_nlp_extract_rejects_invalid_and_empty_lang(api_empty: httpx.Client) -> None:
    for payload in (
        {"text": "Pipe leaking near Guindy", "lang": "fr"},
        {"text": "Pipe leaking", "lang": ""},
    ):
        res = api_empty.post("/nlp/extract", json=payload)
        assert res.status_code == 422, f"Expected 422 for {payload}, got {res.status_code}: {res.text}"


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f8_03_nlp_extract_rejects_missing_fields_and_malformed_json(
    api_empty: httpx.Client,
) -> None:
    for payload in ({}, {"text": "leak"}, {"lang": "en"}):
        res = api_empty.post("/nlp/extract", json=payload)
        assert res.status_code == 422, f"Expected 422 for {payload}, got {res.status_code}"

    malformed = api_empty.post(
        "/nlp/extract",
        content=b"not-json",
        headers={"Content-Type": "application/json"},
    )
    assert malformed.status_code == 422, f"Expected 422 for malformed JSON, got {malformed.status_code}"


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f8_04_nlp_extract_never_guesses_missing_landmark_in_tamil_or_hindi(
    api_empty: httpx.Client,
) -> None:
    samples = [
        ("குழாய் உடைந்து தண்ணீர் போகிறது", "ta", "leaking_pipe"),
        ("पाइप से पानी बह रहा है", "hi", "leaking_pipe"),
    ]
    for text, lang, expected_cat in samples:
        res = api_empty.post("/nlp/extract", json={"text": text, "lang": lang})
        assert res.status_code == 200
        data = res.json()
        assert data["category"] == expected_cat
        assert data["landmark"] == ""
        assert data["landmark_en"] == ""
        assert "landmark" in data["missing"]
        assert data["simulated"] is True


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f8_05_nlp_extract_urgency_other_water_and_2000_char_boundary(
    api_empty: httpx.Client,
) -> None:
    urgent = api_empty.post(
        "/nlp/extract",
        json={"text": "Urgent emergency huge water pipe burst near Guindy", "lang": "en"},
    )
    assert urgent.status_code == 200
    u_data = urgent.json()
    assert u_data["urgency"] == "high"
    assert u_data["category"] == "leaking_pipe"
    assert "guindy" in f"{u_data['landmark']} {u_data['landmark_en']}".lower()

    other = api_empty.post(
        "/nlp/extract",
        json={"text": "Dirty muddy water near Tambaram", "lang": "en"},
    )
    assert other.status_code == 200
    o_data = other.json()
    assert o_data["category"] == "other_water"
    assert "tambaram" in f"{o_data['landmark']} {o_data['landmark_en']}".lower()

    long_text = ("Water pipe leaking near Adyar Roundtana " + ("heavy wastage on street " * 85))[:2000]
    assert len(long_text) == 2000
    long_res = api_empty.post("/nlp/extract", json={"text": long_text, "lang": "en"})
    assert long_res.status_code == 200
    l_data = long_res.json()
    expected_keys = {
        "category",
        "description",
        "landmark",
        "landmark_en",
        "urgency",
        "language",
        "confidence",
        "missing",
        "simulated",
    }
    assert expected_keys.issubset(l_data.keys())
    assert 0.0 <= float(l_data["confidence"]) <= 1.0
    assert l_data["simulated"] is True


@pytest.mark.m2
@pytest.mark.tier2
@pytest.mark.api
def test_t2_f8_06_nlp_extract_demo_mode_false_without_api_key_falls_back_safely(
    empty_db_path,
) -> None:
    handle = start_backend(empty_db_path, demo_mode=False, llm_api_key="")
    try:
        res = httpx.post(
            f"{handle.url}/nlp/extract",
            json={"text": "Tap is broken near Besant Nagar beach", "lang": "en"},
            timeout=10.0,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["category"] == "broken_tap"
        assert data["simulated"] is True
        assert "besant nagar" in f"{data['landmark']} {data['landmark_en']}".lower()
    finally:
        handle.stop()
