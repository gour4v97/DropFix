from email.parser import BytesParser
from email.policy import default as default_policy
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from app.services import stt_whisper
from app.services.nlp import extract_complaint

router = APIRouter(prefix="/nlp", tags=["nlp"])
MAX_AUDIO_BYTES = 10 * 1024 * 1024


class ExtractRequest(BaseModel):
    text: str
    lang: Literal["en", "ta", "hi"]

    @field_validator("text")
    @classmethod
    def validate_non_empty_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("text must not be empty")
        return cleaned


class ExtractResponse(BaseModel):
    category: Literal["leaking_pipe", "overflowing_tank", "broken_tap", "other_water"]
    description: str
    landmark: str
    landmark_en: str
    urgency: Literal["low", "medium", "high"]
    language: Literal["en", "ta", "hi"]
    confidence: float = Field(ge=0.0, le=1.0)
    missing: list[str]
    simulated: bool


@router.post("/extract", response_model=ExtractResponse)
async def extract(payload: ExtractRequest) -> dict:
    return await extract_complaint(payload.text, payload.lang)


def _parse_multipart(content_type: str, body: bytes) -> tuple[bytes, str]:
    msg = BytesParser(policy=default_policy).parsebytes(
        f"Content-Type: {content_type}\r\n\r\n".encode("latin-1") + body
    )
    audio_bytes, lang = b"", "en"
    if msg.is_multipart():
        for part in msg.iter_parts():
            name = part.get_param("name", header="content-disposition")
            payload = part.get_payload(decode=True) or b""
            if name in ("file", "audio"):
                audio_bytes = payload
            elif name == "lang":
                val = payload.decode("utf-8", errors="ignore").strip()
                if val in ("en", "ta", "hi"):
                    lang = val
    return audio_bytes, lang


@router.post("/transcribe")
async def transcribe_audio(request: Request) -> dict:
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Audio file too large (max 10 MB)")
    body = await request.body()
    if len(body) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Audio file too large (max 10 MB)")
    ct = request.headers.get("content-type", "")
    if "multipart/form-data" not in ct:
        raise HTTPException(400, "Expected multipart/form-data")
    audio_bytes, lang = _parse_multipart(ct, body)
    if not audio_bytes:
        raise HTTPException(400, "No audio file provided")
    try:
        return stt_whisper.transcribe(audio_bytes, lang)
    except NotImplementedError as exc:
        raise HTTPException(503, str(exc))
    except Exception as exc:
        raise HTTPException(500, f"Transcription failed: {exc}")
