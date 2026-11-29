"""Whisper STT wrapper (tiny/base only for low-memory hosts)."""
import os
import tempfile

_ALLOWED_MODELS = {"tiny", "base"}
_model = None


def _get_model_name() -> str:
    m = os.getenv("WHISPER_MODEL", "tiny").strip().lower()
    return m if m in _ALLOWED_MODELS else "tiny"


def transcribe(audio_bytes: bytes, lang: str) -> dict:
    global _model
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError as exc:
        raise NotImplementedError("Whisper STT not installed") from exc

    if _model is None:
        _model = WhisperModel(_get_model_name(), device="cpu", compute_type="int8")

    with tempfile.NamedTemporaryFile(suffix=".webm") as tmp:
        tmp.write(audio_bytes)
        tmp.flush()
        segments, _ = _model.transcribe(tmp.name, language=lang or None)
        text = " ".join(s.text.strip() for s in segments if s.text).strip()
    return {"text": text}
