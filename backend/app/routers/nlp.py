from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, field_validator

from app.services.nlp import extract_complaint

router = APIRouter(prefix="/nlp", tags=["nlp"])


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
