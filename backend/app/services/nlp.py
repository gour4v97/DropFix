import json
import logging
import os
import re
from typing import Any

import httpx

logger = logging.getLogger(__name__)

CATEGORIES = ("leaking_pipe", "overflowing_tank", "broken_tap", "other_water")
URGENCIES = ("low", "medium", "high")
LANGUAGES = ("en", "ta", "hi")

_LANDMARK_EN_MAP = {
    "அண்ணா நகர்": "Anna Nagar",
    "அடையாறு": "Adyar",
    "தியாகராய நகர்": "T. Nagar",
    "டி நகர்": "T. Nagar",
    "மயிலாப்பூர்": "Mylapore",
    "வேளச்சேரி": "Velachery",
    "கிண்டி": "Guindy",
    "மரீனா கடற்கரை": "Marina Beach",
    "மெரினா பீச்": "Marina Beach",
    "தாம்பரம்": "Tambaram",
    "கோடம்பாக்கம்": "Kodambakkam",
    "மந்தைவெளி": "Mandaveli",
    "பேருந்து நிலையம்": "Bus Stand",
    "பஸ் ஸ்டாண்ட்": "Bus Stand",
    "கோவில்": "Temple",
    "பள்ளி": "School",
    "மருத்துவமனை": "Hospital",
    "अन्ना नगर": "Anna Nagar",
    "अड्यार": "Adyar",
    "टी नगर": "T. Nagar",
    "मायलापुर": "Mylapore",
    "वेलाचेरी": "Velachery",
    "गिंडी": "Guindy",
    "मरीना बीच": "Marina Beach",
    "तांबरम": "Tambaram",
    "बस स्टैंड": "Bus Stand",
    "बस स्टॉप": "Bus Stop",
    "मंदिर": "Temple",
    "स्कूल": "School",
    "अस्पताल": "Hospital",
}

_GENERIC_LANDMARKS = {
    "road",
    "the road",
    "street",
    "the street",
    "main",
    "main road",
    "main street",
    "area",
    "the area",
    "place",
    "water",
    "pipe",
    "tap",
    "tank",
    "leak",
    "home",
    "house",
    "building",
    "floor",
    "ground",
    "morning",
    "evening",
    "night",
    "afternoon",
    "today",
    "yesterday",
    "now",
    "here",
    "there",
    "all",
    "all times",
    "some time",
    "english",
    "tamil",
    "hindi",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
    "சாலையில்",
    "சாலை",
    "தெரு",
    "இங்கே",
    "அங்கே",
    "सड़क",
    "रास्ते",
    "गली",
    "यहाँ",
    "वहाँ",
    "घर",
    "sadak",
    "gali",
    "yahan",
    "wahan",
}

_COMPLAINT_WORDS = {
    "water",
    "pipe",
    "pipes",
    "tap",
    "taps",
    "tank",
    "tanks",
    "sump",
    "leak",
    "leaking",
    "leaks",
    "leakage",
    "overflow",
    "overflowing",
    "broken",
    "burst",
    "damaged",
    "issue",
    "problem",
    "complaint",
    "dripping",
    "flowing",
    "wasting",
    "waste",
    "please",
    "help",
    "urgent",
    "very",
    "big",
    "heavy",
    "there",
    "here",
    "is",
    "are",
    "was",
    "has",
    "have",
    "been",
    "a",
    "an",
    "the",
    "my",
    "our",
    "aaguthu",
    "aguthu",
    "irukku",
    "iruku",
    "paani",
    "pani",
    "nal",
    "tanki",
    "toota",
    "tuta",
    "beh",
    "raha",
    "rahi",
    "hai",
    "ho",
    "पानी",
    "पाइप",
    "टंकी",
    "नल",
    "रिसाव",
    "குடிநீர்",
    "தண்ணீர்",
    "குழாய்",
    "தொட்டி",
}

_LANDMARK_NOUNS = {
    "bus",
    "stop",
    "stand",
    "station",
    "signal",
    "temple",
    "kovil",
    "koil",
    "mandir",
    "church",
    "mosque",
    "masjid",
    "school",
    "college",
    "hospital",
    "clinic",
    "market",
    "bazaar",
    "park",
    "beach",
    "nagar",
    "puram",
    "colony",
    "extension",
    "layout",
    "salai",
    "cross",
    "junction",
    "gate",
    "tower",
    "bridge",
    "flyover",
    "corner",
    "circle",
    "roundabout",
    "metro",
    "depot",
    "complex",
    "mall",
    "apartments",
    "apartment",
    "lane",
    "avenue",
    "chowk",
    "marg",
    "enclave",
    "garden",
    "lake",
    "pond",
    "office",
    "bank",
    "post",
    "petrol",
    "bunk",
    "pump",
    "theatre",
    "theater",
    "cinema",
    "hotel",
}

_POSTPOSITION_RE = re.compile(
    r"(?i)(?:के\s+पास|के\s+सामने|के\s+बगल\s+में|के\s+पीछे|के\s+नज़दीक|के\s+नजदीक|"
    r"अरुगिल|அருகில்|அருகே|பக்கத்தில்|பக்கத்துல|எதிரில்|எதிரே|முன்பு|முன்னால்|பின்னால்|"
    r"\b(?:ke\s+paas|ke\s+pas|ke\s+samne|ke\s+saamne|ke\s+peeche|ke\s+bagal\s+mein|"
    r"ke\s+nazdeek|pakkathula|pakathula|kitta|arugil|ethiril|edhiril|munnadi)\b)"
)

_STRONG_PREP_RE = re.compile(
    r"(?i)\b(in\s+front\s+of|next\s+to|close\s+to|near\s+to|near|opposite|beside|behind|outside)\b"
)

_WEAK_PREP_RE = re.compile(r"(?i)\b(at|on|in)\b")

_SENTENCE_DOT = r"(?<!\b[A-Za-z])(?<!\bSt)(?<!\bDr)(?<!\bMr)(?<!\bMs)(?<!\bMt)(?<!\bMrs)(?<!\bNo)\."

_STOP_TAIL_RE = re.compile(
    rf"(?i)(?:[,;!?]|{_SENTENCE_DOT}|\b(?:pipe|pipes|water|tank|tanks|sump|tap|taps|nal|tanki|"
    r"leak|leaking|leaks|leakage|overflow|overflowing|broken|burst|dripping|flowing|"
    r"is|are|was|were|has|have|since|from|for|and|but|which|that|because|"
    r"aaguthu|aguthu|irukku|iruku|hai|ho|raha|rahi|se|me|mein)\b|"
    r"पानी|पाइप|टंकी|नल|रिस|बह|தண்ணீர்|குடிநீர்|குழாய்|தொட்டி|கசிகிறது|உடைந்து)"
)

_CLAUSE_SPLIT_RE = re.compile(
    rf"(?i)(?:[,;!?]|{_SENTENCE_DOT}|\b(?:is|are|was|hai|ho|raha|rahi|aaguthu|aguthu|irukku|mein|me|par)\b|"
    r"है|हैं|रहा|रही|में|पर|இல்|உள்ளது)"
)

_SYSTEM_PROMPT = (
    "Extract civic water-complaint details from citizen text (English, Tamil, Tanglish, Hindi, or Hinglish). "
    "Return ONLY valid JSON with keys: "
    "category ('leaking_pipe'|'overflowing_tank'|'broken_tap'|'other_water'), "
    "description (concise summary in original language or English), "
    "landmark (exact location/landmark from text, or '' if NOT mentioned — NEVER invent or guess a landmark), "
    "landmark_en (English name/transliteration of landmark, or '' if landmark is ''), "
    "urgency ('low'|'medium'|'high'), "
    "language ('en'|'ta'|'hi'), "
    "confidence (number 0.0 to 1.0), "
    "missing (array of missing field names; include 'landmark' whenever landmark is '')."
)


def is_demo_mode() -> bool:
    return (os.getenv("DEMO_MODE") or "true").strip().lower() in {"1", "true", "yes"}


def _translate_landmark(landmark: str) -> str:
    if not landmark:
        return ""
    if landmark in _LANDMARK_EN_MAP:
        return _LANDMARK_EN_MAP[landmark]
    translated = landmark
    for src, dst in _LANDMARK_EN_MAP.items():
        if src in translated:
            translated = translated.replace(src, dst)
    translated = re.sub(r"\s+", " ", translated).strip()
    return translated or landmark


def _clean_candidate(raw: str) -> str:
    cleaned = re.sub(r"^[\s,.:;\-]+|[\s,.:;\-]+$", "", raw)
    cleaned = re.sub(r"^(?:the|a|an|ek)\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _is_generic_landmark(candidate: str) -> bool:
    if not candidate:
        return True
    low = candidate.lower().strip()
    if low in _GENERIC_LANDMARKS or not re.search(r"[^\W\d_]", low):
        return True
    tokens = [t.lower() for t in re.findall(r"[A-Za-z0-9']+", candidate)]
    if tokens and all(t in _COMPLAINT_WORDS or t in _GENERIC_LANDMARKS for t in tokens):
        return True
    return False


def _extract_landmark(text: str) -> str:
    # 1. Postposition markers (Hindi / Hinglish / Tamil / Tanglish)
    for match in _POSTPOSITION_RE.finditer(text):
        left = text[: match.start()]
        clauses = _CLAUSE_SPLIT_RE.split(left)
        segment = clauses[-1] if clauses else left
        words = segment.strip().split()
        # Strip leading complaint words if any leaked into the start of the segment
        while words and words[0].lower().strip(",.;:") in _COMPLAINT_WORDS:
            words.pop(0)
        candidate = _clean_candidate(" ".join(words[-5:]))
        if candidate and not _is_generic_landmark(candidate):
            return candidate

    # 2. Strong English prepositions ("near ...", "opposite ...", etc.)
    for match in _STRONG_PREP_RE.finditer(text):
        before = text[: match.start()].strip()
        after = text[match.end() :]
        stop = _STOP_TAIL_RE.search(after)
        right_raw = after[: stop.start()] if stop else after
        right = _clean_candidate(right_raw)
        if not right or _is_generic_landmark(right):
            continue

        # Preserve 1-3 word non-complaint place prefix directly before preposition (e.g. "T Nagar near bus stop")
        prefix_tokens: list[str] = []
        before_words = before.split()
        for tok in reversed(before_words[-3:]):
            bare = tok.strip(",.;:")
            if not bare or bare.lower() in _COMPLAINT_WORDS:
                break
            if bare[0].isupper() or bare.lower() in _LANDMARK_NOUNS:
                prefix_tokens.insert(0, bare)
            else:
                break

        if prefix_tokens and len(right.split()) <= 4:
            combined = _clean_candidate(f"{' '.join(prefix_tokens)} {right}")
            if combined and not _is_generic_landmark(combined):
                return combined
        return right

    # 3. Weak English prepositions ("at ...", "on ...", "in ...") gated by landmark noun or capitalized place
    for match in _WEAK_PREP_RE.finditer(text):
        after = text[match.end() :]
        stop = _STOP_TAIL_RE.search(after)
        right_raw = after[: stop.start()] if stop else after
        candidate = _clean_candidate(right_raw)
        if not candidate or _is_generic_landmark(candidate):
            continue
        words = [w.strip(",.;:") for w in candidate.split() if w.strip(",.;:")]
        if not words or len(words) > 5:
            continue
        has_landmark_noun = any(w.lower() in _LANDMARK_NOUNS for w in words)
        has_proper_place = any(
            len(w) > 1 and w[0].isupper() and w.lower() not in _COMPLAINT_WORDS and w.lower() not in _GENERIC_LANDMARKS
            for w in words
        )
        # Reject generic "road"/"street" unless paired with a proper place or another landmark noun
        if words[-1].lower() in {"road", "street"} and not has_proper_place and not has_landmark_noun:
            continue
        if has_landmark_noun or has_proper_place:
            return candidate

    return ""


def _detect_category(text: str) -> str:
    low = text.lower()
    if any(
        kw in low
        for kw in (
            "overflow",
            "tank",
            "sump",
            "tanki",
            "टंकी",
            "टैंक",
            "ओवरफ्लो",
            "बह रही",
            "தொட்டி",
            "வழி",
            "நிரம்பி",
            "thotti",
            "vazhi",
        )
    ):
        return "overflowing_tank"
    if re.search(r"(?i)\b(tap|taps|faucet|handpump|hand\s+pump|nal)\b", text) or any(
        kw in low for kw in ("नल", "टोंटी", "டேப்", "கைப்பம்பு")
    ):
        return "broken_tap"
    if any(
        kw in low
        for kw in (
            "pipe",
            "leak",
            "burst",
            "pipeline",
            "water main",
            "drip",
            "पाइप",
            "रिसाव",
            "रिस",
            "लीक",
            "फूट",
            "குழாய்",
            "கசிவு",
            "கசிகிறது",
            "உடைந்து",
            "உடைந்துள்ளது",
            "oluguthu",
            "ozhuguthu",
            "udainthu",
        )
    ):
        return "leaking_pipe"
    return "other_water"


def _detect_urgency(text: str) -> str:
    low = text.lower()
    if any(
        kw in low
        for kw in (
            "urgent",
            "emergency",
            "heavy",
            "heavily",
            "flood",
            "burst",
            "huge",
            "major",
            "severe",
            "dangerous",
            "immediately",
            "fast",
            "அவசர",
            "அதிகம்",
            "வெள்ளம்",
            "तुरंत",
            "भारी",
            "आपात",
            "खतरनाक",
            "zyada",
            "romba",
        )
    ):
        return "high"
    if any(
        kw in low
        for kw in (
            "minor",
            "small",
            "slow",
            "drip",
            "dripping",
            "little",
            "slight",
            "சிறிய",
            "மெதுவாக",
            "கொஞ்சம்",
            "कम",
            "धीरे",
            "थोड़ा",
            "हल्का",
            "konjam",
            "thoda",
            "halka",
        )
    ):
        return "low"
    return "medium"


def _normalize_result(raw: dict[str, Any], text: str, lang: str, simulated: bool) -> dict[str, Any]:
    category = str(raw.get("category") or "").strip()
    if category not in CATEGORIES:
        category = "other_water"

    urgency = str(raw.get("urgency") or "").strip()
    if urgency not in URGENCIES:
        urgency = "medium"

    language = str(raw.get("language") or "").strip()
    if language not in LANGUAGES:
        language = lang if lang in LANGUAGES else "en"

    description = str(raw.get("description") or "").strip() or text.strip()
    landmark = str(raw.get("landmark") or "").strip()
    if _is_generic_landmark(landmark):
        landmark = ""

    if not landmark:
        landmark_en = ""
    else:
        landmark_en = str(raw.get("landmark_en") or "").strip() or _translate_landmark(landmark)

    raw_conf = raw.get("confidence")
    try:
        confidence = float(raw_conf)
    except (TypeError, ValueError):
        confidence = 0.75 if landmark else 0.5
    confidence = round(max(0.0, min(1.0, confidence)), 2)

    missing: list[str] = []
    raw_missing = raw.get("missing")
    if isinstance(raw_missing, list):
        for item in raw_missing:
            key = str(item).strip()
            if key and key not in missing:
                missing.append(key)

    if not landmark and "landmark" not in missing:
        missing.append("landmark")
    elif landmark and "landmark" in missing:
        missing = [item for item in missing if item != "landmark"]

    return {
        "category": category,
        "description": description,
        "landmark": landmark,
        "landmark_en": landmark_en,
        "urgency": urgency,
        "language": language,
        "confidence": confidence,
        "missing": missing,
        "simulated": simulated,
    }


def _extract_keywords(text: str, lang: str) -> dict[str, Any]:
    category = _detect_category(text)
    urgency = _detect_urgency(text)
    landmark = _extract_landmark(text)

    if landmark:
        confidence = 0.85 if category != "other_water" else 0.72
        missing: list[str] = []
    else:
        confidence = 0.53 if category != "other_water" else 0.45
        missing = ["landmark"]

    return _normalize_result(
        {
            "category": category,
            "description": text.strip(),
            "landmark": landmark,
            "landmark_en": _translate_landmark(landmark) if landmark else "",
            "urgency": urgency,
            "language": lang,
            "confidence": confidence,
            "missing": missing,
        },
        text=text,
        lang=lang,
        simulated=True,
    )


def _strip_json_fences(content: str) -> str:
    stripped = content.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE)
        stripped = re.sub(r"\s*```$", "", stripped)
    return stripped.strip()


async def _call_llm(text: str, lang: str, api_key: str) -> dict[str, Any]:
    provider = (os.getenv("LLM_PROVIDER") or "openai").strip().lower()
    model = (os.getenv("LLM_MODEL") or "").strip()
    base_url = (os.getenv("LLM_BASE_URL") or "").strip()
    user_prompt = f"Language: {lang}\nComplaint: {text}"

    async with httpx.AsyncClient(timeout=15.0) as client:
        if provider == "gemini":
            chosen_model = model or "gemini-2.0-flash"
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{chosen_model}:generateContent?key={api_key}"
            )
            resp = await client.post(
                url,
                json={
                    "systemInstruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
                    "contents": [{"parts": [{"text": user_prompt}]}],
                    "generationConfig": {
                        "temperature": 0.1,
                        "responseMimeType": "application/json",
                    },
                },
            )
            resp.raise_for_status()
            data = resp.json()
            raw_content = data["candidates"][0]["content"]["parts"][0]["text"]
        else:
            chosen_model = model or "gpt-4o-mini"
            endpoint = f"{base_url.rstrip('/')}/chat/completions" if base_url else "https://api.openai.com/v1/chat/completions"
            resp = await client.post(
                endpoint,
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": chosen_model,
                    "temperature": 0.1,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": _SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()
            raw_content = data["choices"][0]["message"]["content"]

    parsed = json.loads(_strip_json_fences(raw_content))
    if not isinstance(parsed, dict):
        raise ValueError("LLM response JSON must be an object")
    return _normalize_result(parsed, text=text, lang=lang, simulated=False)


async def extract_complaint(text: str, lang: str) -> dict[str, Any]:
    api_key = (os.getenv("LLM_API_KEY") or "").strip()
    if is_demo_mode() or not api_key:
        return _extract_keywords(text, lang)

    try:
        return await _call_llm(text, lang, api_key)
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
        logger.warning("LLM extraction failed (%s); falling back to keyword mode", exc)
        return _extract_keywords(text, lang)
