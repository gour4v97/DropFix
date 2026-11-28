from __future__ import annotations

import httpx
import pytest


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f8_01_nlp_extract_english_complete(api_empty: httpx.Client) -> None:
    res = api_empty.post(
        "/nlp/extract",
        json={
            "text": "There is a burst water pipe leaking heavily near Anna Nagar Roundtana",
            "lang": "en",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["category"] == "leaking_pipe"
    assert "anna nagar" in f"{data['landmark']} {data['landmark_en']}".lower()
    assert data["language"] == "en"
    assert data["missing"] == []
    assert data["simulated"] is True
    assert 0.0 <= float(data["confidence"]) <= 1.0
    assert data["urgency"] in {"low", "medium", "high"}


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f8_02_nlp_extract_tamil_complete(api_empty: httpx.Client) -> None:
    res = api_empty.post(
        "/nlp/extract",
        json={
            "text": "அடையாறு பேருந்து நிலையம் அருகே தண்ணீர் குழாய் உடைந்து கசிகிறது",
            "lang": "ta",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["category"] == "leaking_pipe"
    assert data["language"] == "ta"
    assert str(data["landmark"]).strip() != ""
    assert data["missing"] == []
    assert data["simulated"] is True


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f8_03_nlp_extract_hindi_overflowing_tank(api_empty: httpx.Client) -> None:
    res = api_empty.post(
        "/nlp/extract",
        json={
            "text": "टी नगर बस स्टैंड के पास पानी की टंकी ओवरफ्लो हो रही है",
            "lang": "hi",
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["category"] == "overflowing_tank"
    assert data["language"] == "hi"
    assert str(data["landmark"]).strip() != ""
    assert data["missing"] == []
    assert data["simulated"] is True


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f8_04_nlp_extract_tanglish_and_hinglish_broken_tap(api_empty: httpx.Client) -> None:
    res_ta = api_empty.post(
        "/nlp/extract",
        json={"text": "Velachery station kitta tap broken ah irukku", "lang": "ta"},
    )
    assert res_ta.status_code == 200
    d_ta = res_ta.json()
    assert d_ta["category"] == "broken_tap"
    assert "velachery" in f"{d_ta['landmark']} {d_ta['landmark_en']}".lower()
    assert d_ta["simulated"] is True

    res_hi = api_empty.post(
        "/nlp/extract",
        json={"text": "Mylapore temple ke paas nal toot gaya hai", "lang": "hi"},
    )
    assert res_hi.status_code == 200
    d_hi = res_hi.json()
    assert d_hi["category"] == "broken_tap"
    assert "mylapore" in f"{d_hi['landmark']} {d_hi['landmark_en']}".lower()
    assert d_hi["simulated"] is True


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f8_05_nlp_extract_strict_json_schema_across_all_categories(
    api_empty: httpx.Client,
) -> None:
    samples = [
        ("Pipe leaking near Guindy station", "leaking_pipe"),
        ("Water tank overflowing near T Nagar market", "overflowing_tank"),
        ("Public tap broken near Marina beach", "broken_tap"),
        ("Contaminated muddy water near Saidapet bridge", "other_water"),
    ]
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
    for text, expected_cat in samples:
        res = api_empty.post("/nlp/extract", json={"text": text, "lang": "en"})
        assert res.status_code == 200
        data = res.json()
        assert expected_keys.issubset(data.keys())
        assert data["category"] == expected_cat
        assert isinstance(data["missing"], list)
        assert isinstance(data["simulated"], bool)


@pytest.mark.m2
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f8_06_nlp_extract_never_guesses_missing_landmark(api_empty: httpx.Client) -> None:
    res = api_empty.post(
        "/nlp/extract",
        json={"text": "Water pipe is leaking badly since morning", "lang": "en"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["category"] == "leaking_pipe"
    assert data["landmark"] == ""
    assert data["landmark_en"] == ""
    assert "landmark" in data["missing"]
    assert data["simulated"] is True
