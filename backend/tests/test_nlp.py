import json
from pathlib import Path
from fastapi.testclient import TestClient
import httpx
import pytest

from app.db import get_db_path
from app.main import _cors_origins, app


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setenv("DROPFIX_DB_PATH", str(tmp_path / "test_nlp.db"))
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)


def _assert_strict_9_keys(body: dict) -> None:
    expected = {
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
    assert set(body.keys()) == expected
    assert body["category"] in {"leaking_pipe", "overflowing_tank", "broken_tap", "other_water"}
    assert body["urgency"] in {"low", "medium", "high"}
    assert body["language"] in {"en", "ta", "hi"}
    assert 0.0 <= body["confidence"] <= 1.0
    assert isinstance(body["missing"], list)
    assert isinstance(body["simulated"], bool)


def test_extract_english_with_landmark():
    with TestClient(app) as client:
        res = client.post(
            "/nlp/extract",
            json={"text": "Water pipe is leaking near Anna Nagar bus stand", "lang": "en"},
        )
    assert res.status_code == 200
    data = res.json()
    _assert_strict_9_keys(data)
    assert data["category"] == "leaking_pipe"
    assert data["landmark"] == "Anna Nagar bus stand"
    assert data["landmark_en"] == "Anna Nagar bus stand"
    assert data["missing"] == []
    assert data["confidence"] >= 0.6
    assert data["simulated"] is True


def test_extract_tamil_script_with_landmark():
    with TestClient(app) as client:
        res = client.post(
            "/nlp/extract",
            json={"text": "அண்ணா நகர் அருகில் குடிநீர் குழாய் உடைந்துள்ளது", "lang": "ta"},
        )
    assert res.status_code == 200
    data = res.json()
    _assert_strict_9_keys(data)
    assert data["category"] == "leaking_pipe"
    assert data["language"] == "ta"
    assert data["landmark"] == "அண்ணா நகர்"
    assert data["landmark_en"] == "Anna Nagar"
    assert data["missing"] == []
    assert data["simulated"] is True


def test_extract_tanglish_with_landmark():
    with TestClient(app) as client:
        res1 = client.post(
            "/nlp/extract",
            json={"text": "T Nagar near bus stop pipe leak aaguthu", "lang": "ta"},
        )
        res2 = client.post(
            "/nlp/extract",
            json={"text": "Anna Nagar pakkathula tank overflow aaguthu", "lang": "ta"},
        )
    assert res1.status_code == 200
    d1 = res1.json()
    _assert_strict_9_keys(d1)
    assert d1["category"] == "leaking_pipe"
    assert d1["landmark"] == "T Nagar bus stop"
    assert d1["missing"] == []
    assert d1["simulated"] is True

    assert res2.status_code == 200
    d2 = res2.json()
    _assert_strict_9_keys(d2)
    assert d2["category"] == "overflowing_tank"
    assert d2["landmark"] == "Anna Nagar"
    assert d2["missing"] == []
    assert d2["simulated"] is True


def test_extract_hindi_script_with_landmark():
    with TestClient(app) as client:
        res = client.post(
            "/nlp/extract",
            json={"text": "मरीना बीच के पास पानी की टंकी बह रही है", "lang": "hi"},
        )
    assert res.status_code == 200
    data = res.json()
    _assert_strict_9_keys(data)
    assert data["category"] == "overflowing_tank"
    assert data["language"] == "hi"
    assert data["landmark"] == "मरीना बीच"
    assert data["landmark_en"] == "Marina Beach"
    assert data["missing"] == []
    assert data["simulated"] is True


def test_extract_hinglish_with_landmark():
    with TestClient(app) as client:
        res = client.post(
            "/nlp/extract",
            json={"text": "Adyar signal ke paas nal toota hai", "lang": "hi"},
        )
    assert res.status_code == 200
    data = res.json()
    _assert_strict_9_keys(data)
    assert data["category"] == "broken_tap"
    assert data["landmark"] == "Adyar signal"
    assert data["missing"] == []
    assert data["simulated"] is True


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("Water pipe is leaking heavily since morning", "en"),
        ("Pipe leaking on the road", "en"),
        ("Pipe leaking on main road", "en"),
        ("Pipe leaking near main road", "en"),
        ("Pipe leaking near 123", "en"),
        ("Broken tap at 456", "en"),
        ("குடிநீர் குழாய் உடைந்துள்ளது", "ta"),
        ("பைப் லீக் ஆகுது", "ta"),
        ("पानी का पाइप टूट गया है", "hi"),
        ("nal toota hai sadak par", "hi"),
    ],
)
def test_extract_missing_landmark_never_guessed(text: str, lang: str):
    with TestClient(app) as client:
        res = client.post("/nlp/extract", json={"text": text, "lang": lang})
    assert res.status_code == 200
    data = res.json()
    _assert_strict_9_keys(data)
    assert data["landmark"] == ""
    assert data["landmark_en"] == ""
    assert "landmark" in data["missing"]
    assert data["confidence"] == (0.45 if data["category"] == "other_water" else 0.65)
    assert data["simulated"] is True


def test_extract_abbreviations_alphanumeric_landmarks_and_heavily_urgency():
    with TestClient(app) as client:
        r_heavily = client.post(
            "/nlp/extract",
            json={"text": "Water pipe is leaking heavily since morning", "lang": "en"},
        )
        r_t_nagar_hi = client.post(
            "/nlp/extract",
            json={"text": "T. Nagar mandir ke paas pipe leak hai", "lang": "hi"},
        )
        r_st_thomas = client.post(
            "/nlp/extract",
            json={"text": "St. Thomas Mount ke paas nal toota hai", "lang": "hi"},
        )
        r_t_nagar_en = client.post(
            "/nlp/extract",
            json={"text": "Water pipe is leaking near T. Nagar bus stand", "lang": "en"},
        )
        r_dr = client.post(
            "/nlp/extract",
            json={"text": "Broken tap near Dr. Nair Road", "lang": "en"},
        )
        r_sector = client.post(
            "/nlp/extract",
            json={"text": "Water pipe leaking near Sector 5", "lang": "en"},
        )

    assert r_heavily.status_code == 200
    assert r_heavily.json()["urgency"] == "high"

    assert r_t_nagar_hi.status_code == 200
    assert r_t_nagar_hi.json()["landmark"] == "T. Nagar mandir"

    assert r_st_thomas.status_code == 200
    assert r_st_thomas.json()["landmark"] == "St. Thomas Mount"

    assert r_t_nagar_en.status_code == 200
    assert r_t_nagar_en.json()["landmark"] == "T. Nagar bus stand"

    assert r_dr.status_code == 200
    assert r_dr.json()["landmark"] == "Dr. Nair Road"

    assert r_sector.status_code == 200
    assert r_sector.json()["landmark"] == "Sector 5"


def test_demo_mode_blank_and_missing_key(monkeypatch):
    with TestClient(app) as client:
        monkeypatch.setenv("DEMO_MODE", "")
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["demo_mode"] is True

        res_blank = client.post(
            "/nlp/extract",
            json={"text": "Broken tap near Guindy", "lang": "en"},
        )
        assert res_blank.status_code == 200
        assert res_blank.json()["simulated"] is True

        monkeypatch.setenv("DEMO_MODE", "false")
        monkeypatch.setenv("LLM_API_KEY", "")
        res_nokey = client.post(
            "/nlp/extract",
            json={"text": "Broken tap near Guindy", "lang": "en"},
        )
        assert res_nokey.status_code == 200
        assert res_nokey.json()["simulated"] is True


@pytest.mark.parametrize(
    "payload",
    [
        {"text": "", "lang": "en"},
        {"text": "   \t\n ", "lang": "ta"},
        {"text": "Pipe leaking near Adyar", "lang": "fr"},
        {"lang": "en"},
    ],
)
def test_extract_validation_422(payload: dict):
    with TestClient(app) as client:
        res = client.post("/nlp/extract", json=payload)
    assert res.status_code == 422


def test_extract_llm_mode_mocked_openai_and_gemini_and_fallback(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("LLM_API_KEY", "sk-test-key")

    class FakeAsyncClient:
        def __init__(self, handler):
            self._handler = handler

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, **kwargs):
            return self._handler(url, kwargs)

    def openai_ok(url, kwargs):
        assert url == "https://api.openai.com/v1/chat/completions"
        payload = {
            "category": "broken_tap",
            "description": "Public tap broken at Mylapore tank",
            "landmark": "Mylapore tank",
            "landmark_en": "Mylapore tank",
            "urgency": "high",
            "language": "en",
            "confidence": 0.94,
            "missing": [],
        }
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(payload)}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: FakeAsyncClient(openai_ok))
    with TestClient(app) as client:
        res_oa = client.post("/nlp/extract", json={"text": "Tap broken near Mylapore tank", "lang": "en"})
    assert res_oa.status_code == 200
    d_oa = res_oa.json()
    _assert_strict_9_keys(d_oa)
    assert d_oa["simulated"] is False
    assert d_oa["category"] == "broken_tap"
    assert d_oa["landmark"] == "Mylapore tank"
    assert d_oa["urgency"] == "high"
    assert d_oa["confidence"] == 0.94

    def gemini_ok(url, kwargs):
        assert "generativelanguage.googleapis.com" in url
        payload = {
            "category": "leaking_pipe",
            "description": "Pipe leak near Marina",
            "landmark": "மெரினா பீச்",
            "landmark_en": "Marina Beach",
            "urgency": "medium",
            "language": "ta",
            "confidence": 0.91,
            "missing": [],
        }
        wrapped = f"```json\n{json.dumps(payload)}\n```"
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": wrapped}]}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: FakeAsyncClient(gemini_ok))
    with TestClient(app) as client:
        res_gm = client.post("/nlp/extract", json={"text": "மெரினா பீச் அருகில் குழாய் கசிவு", "lang": "ta"})
    assert res_gm.status_code == 200
    d_gm = res_gm.json()
    _assert_strict_9_keys(d_gm)
    assert d_gm["simulated"] is False
    assert d_gm["landmark_en"] == "Marina Beach"

    def llm_broken(url, kwargs):
        raise httpx.ConnectError("network down", request=httpx.Request("POST", url))

    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: FakeAsyncClient(llm_broken))
    with TestClient(app) as client:
        res_fb = client.post("/nlp/extract", json={"text": "Pipe leaking near Adyar depot", "lang": "en"})
    assert res_fb.status_code == 200
    d_fb = res_fb.json()
    _assert_strict_9_keys(d_fb)
    assert d_fb["simulated"] is True
    assert d_fb["category"] == "leaking_pipe"
    assert d_fb["landmark"] == "Adyar depot"


def test_database_path_env_precedence_and_cors(monkeypatch, tmp_path):
    primary = tmp_path / "primary.db"
    secondary = tmp_path / "secondary.db"
    monkeypatch.setenv("DROPFIX_DB_PATH", str(secondary))
    monkeypatch.setenv("DATABASE_PATH", str(primary))
    assert get_db_path() == Path(primary)

    monkeypatch.setenv("DATABASE_PATH", "   ")
    assert get_db_path() == Path(secondary)

    monkeypatch.setenv("CORS_ORIGINS", "https://app.example.com, https://admin.example.com")
    assert _cors_origins() == ["https://app.example.com", "https://admin.example.com"]
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert _cors_origins() == ["http://localhost:5173", "http://127.0.0.1:5173"]

    with TestClient(app) as client:
        ok_localhost = client.get("/health", headers={"Origin": "http://localhost:4173"})
        assert ok_localhost.headers.get("access-control-allow-origin") == "http://localhost:4173"

        ok_loopback = client.get("/health", headers={"Origin": "http://127.0.0.1:9999"})
        assert ok_loopback.headers.get("access-control-allow-origin") == "http://127.0.0.1:9999"

        bad_origin = client.get("/health", headers={"Origin": "https://evil.example"})
        assert bad_origin.headers.get("access-control-allow-origin") is None


def test_transcribe_endpoint(monkeypatch):
    from app.services import stt_whisper

    with TestClient(app) as client:
        monkeypatch.setattr(stt_whisper, "transcribe", lambda b, lang: {"text": f"{lang}:{len(b)}"})
        ok = client.post(
            "/nlp/transcribe",
            files={"file": ("rec.webm", b"webmdata", "audio/webm")},
            data={"lang": "ta"},
        )
        assert ok.status_code == 200
        assert ok.json() == {"text": "ta:8"}

        too_big = client.post(
            "/nlp/transcribe",
            files={"file": ("big.webm", b"x" * (10 * 1024 * 1024 + 1), "audio/webm")},
            data={"lang": "en"},
        )
        assert too_big.status_code == 413

        def _unimpl(_b, _l):
            raise NotImplementedError("Whisper STT not installed")

        monkeypatch.setattr(stt_whisper, "transcribe", _unimpl)
        unavail = client.post(
            "/nlp/transcribe",
            files={"file": ("rec.webm", b"abc", "audio/webm")},
            data={"lang": "hi"},
        )
        assert unavail.status_code == 503
