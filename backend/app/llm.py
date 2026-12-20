import hashlib
import json
import logging
import os
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel

from .schemas import Receipt

load_dotenv()

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent.parent
FIXTURES_DIR = BACKEND_DIR / "fixtures"
CACHE_DIR = BACKEND_DIR / ".cache"

SYSTEM_PROMPT = (
    "You read receipt photos and one short sentence from the user. "
    "Do NOT do arithmetic totals yourself; just transcribe what is printed. "
    "Return JSON matching the schema with: "
    "receipts (one per receipt image: vendor, category 'meals' | 'travel' | 'other', "
    "items [{name, amount}], taxes [amount], printed_total), "
    "people (list of names from the sentence, always including 'me'), "
    "and payer (name of the person who paid, default 'me' unless the sentence says otherwise). "
    "Format EVERY money amount as a STRING with exactly two decimal places (for example '84.00')."
)


class UnderstandResult(BaseModel):
    receipts: list[Receipt]
    people: list[str]
    payer: str


def is_demo_mode() -> bool:
    return os.getenv("DEMO_MODE", "0").strip() == "1"


def is_cache_first() -> bool:
    return os.getenv("CACHE_FIRST", "0").strip() == "1"


def demo_result() -> UnderstandResult:
    """Return the built-in synthetic fixtures with no network call."""
    scenario = os.getenv("DEMO_SCENARIO", "").strip().lower()
    dinner_file = "dinner_bad.json" if scenario == "bad" else "dinner.json"
    dinner = Receipt.model_validate(
        json.loads((FIXTURES_DIR / dinner_file).read_text(encoding="utf-8"))
    )
    auto = Receipt.model_validate(
        json.loads((FIXTURES_DIR / "auto.json").read_text(encoding="utf-8"))
    )
    return UnderstandResult(
        receipts=[dinner, auto],
        people=["me", "Sayan", "Rishan"],
        payer="me",
    )


def _build_prompt(transcript: str) -> str:
    return f"{SYSTEM_PROMPT}\n\nUser sentence: {transcript.strip()}"


def _cache_key(image_bytes_list: list[bytes], prompt: str) -> str:
    """Hash image bytes and prompt text to build a deterministic disk cache key."""
    digest = hashlib.sha256()
    for data in image_bytes_list:
        digest.update(data)
        digest.update(b"\x00")
    digest.update(prompt.encode("utf-8"))
    return digest.hexdigest()


def _read_cache(key: str) -> UnderstandResult | None:
    path = CACHE_DIR / f"{key}.json"
    if not path.exists():
        return None
    try:
        return UnderstandResult.model_validate_json(path.read_text(encoding="utf-8"))
    except Exception:
        logger.warning("Ignoring unreadable cache entry %s", key[:12])
        return None


def _write_cache(key: str, result: UnderstandResult) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / f"{key}.json"
    path.write_text(result.model_dump_json(indent=2), encoding="utf-8")


def _detect_mime(data: bytes) -> str:
    """Infer a safe image MIME type from header bytes."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"RIFF") and b"WEBP" in data[:16]:
        return "image/webp"
    return "image/jpeg"


_ALLOWED_CATEGORIES = {"meals", "travel", "other"}
_EXCLUDE_ME_RE = re.compile(r"\b(?:without|exclude|excluding|except|not)\s+me\b", re.IGNORECASE)
_PAID_RE = re.compile(
    r"\b(?:([A-Za-z][A-Za-z0-9_-]*)\s+paid|paid\s+by\s+([A-Za-z][A-Za-z0-9_-]*))\b",
    re.IGNORECASE,
)


def _normalize_amount(value: Any) -> str:
    """Strip currency symbols/commas/spaces and format as two-decimal Decimal string."""
    if isinstance(value, bool) or value is None:
        raise ValueError("Invalid money value")
    cleaned = str(value).strip()
    cleaned = re.sub(r"(?i)\b(?:rs\.?|inr)\b", "", cleaned)
    cleaned = re.sub(r"[₹$€£,\s]", "", cleaned)
    if not cleaned:
        raise ValueError("Empty money value")
    return f"{Decimal(cleaned).quantize(Decimal('0.01'))}"


def _normalize_people(raw_people: Any, transcript: str) -> list[str]:
    """Trim, merge case-insensitive duplicates keeping first spelling, and ensure 'me'."""
    seen: dict[str, str] = {}
    if isinstance(raw_people, list):
        for entry in raw_people:
            name = str(entry).strip()
            if not name:
                continue
            key = name.casefold()
            if key not in seen:
                seen[key] = name

    excludes_me = bool(_EXCLUDE_ME_RE.search(transcript or ""))
    people = list(seen.values())
    if not excludes_me and "me" not in seen:
        people.insert(0, "me")
    return people


def _resolve_payer(people: list[str], transcript: str) -> str:
    """Use the person named as paying in the transcript, otherwise 'me'."""
    match = _PAID_RE.search(transcript or "")
    if not match:
        return "me"
    candidate = (match.group(1) or match.group(2) or "").strip()
    if not candidate or candidate.casefold() in {"i", "me"}:
        return "me"
    for person in people:
        if person.casefold() == candidate.casefold():
            return person
    return candidate


def _normalize_payload(payload: Any, transcript: str) -> dict[str, Any]:
    """Normalize raw model JSON before Pydantic validation."""
    if not isinstance(payload, dict):
        raise ValueError("Model output must be a JSON object")

    raw_receipts = payload.get("receipts")
    if not isinstance(raw_receipts, list) or len(raw_receipts) == 0:
        raise ValueError("Model returned zero receipts")

    receipts: list[dict[str, Any]] = []
    for raw_receipt in raw_receipts:
        if not isinstance(raw_receipt, dict):
            raise ValueError("Receipt entry must be an object")
        raw_items = raw_receipt.get("items")
        if not isinstance(raw_items, list) or len(raw_items) == 0:
            raise ValueError("Receipt has no items")

        category = str(raw_receipt.get("category", "")).strip().lower()
        if category not in _ALLOWED_CATEGORIES:
            category = "other"

        items = [
            {
                "name": str(item.get("name", "")).strip(),
                "amount": _normalize_amount(item.get("amount")),
            }
            for item in raw_items
        ]
        taxes = [_normalize_amount(t) for t in (raw_receipt.get("taxes") or [])]

        receipts.append(
            {
                "vendor": str(raw_receipt.get("vendor", "")).strip() or "Unknown",
                "category": category,
                "items": items,
                "taxes": taxes,
                "printed_total": _normalize_amount(raw_receipt.get("printed_total")),
            }
        )

    people = _normalize_people(payload.get("people"), transcript)
    payer = _resolve_payer(people, transcript)
    return {"receipts": receipts, "people": people, "payer": payer}


def _call_model(
    client: Any,
    model: str,
    image_bytes_list: list[bytes],
    prompt: str,
    transcript: str,
    timeout_ms: int = 10_000,
) -> UnderstandResult:
    """Run one multimodal Gemini request, normalize, and validate the JSON response."""
    contents: list[Any] = [
        types.Part.from_bytes(data=data, mime_type=_detect_mime(data))
        for data in image_bytes_list
    ]
    contents.append(prompt)

    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_json_schema=UnderstandResult.model_json_schema(),
        http_options=types.HttpOptions(timeout=timeout_ms),
    )
    response = client.models.generate_content(
        model=model,
        contents=contents,
        config=config,
    )
    raw_text = response.text or ""
    payload = _normalize_payload(json.loads(raw_text), transcript)
    return UnderstandResult.model_validate(payload)


def extract_with_source(
    image_bytes_list: list[bytes],
    transcript: str,
    client: Any | None = None,
) -> tuple[UnderstandResult, str]:
    """Extract receipts, people, and payer, returning (result, source).

    source is one of "live", "cache", or "demo".
    """
    if is_demo_mode():
        return demo_result(), "demo"

    prompt = _build_prompt(transcript)
    key = _cache_key(image_bytes_list, prompt)

    if is_cache_first():
        cached = _read_cache(key)
        if cached is not None:
            return cached, "cache"

    model = os.getenv("GEMINI_MODEL", "").strip()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if client is None and api_key and model:
        client = genai.Client(api_key=api_key)

    live_failure_reason: str | None = None
    if client is not None:
        for attempt in range(2):
            try:
                result = _call_model(client, model, image_bytes_list, prompt, transcript)
                _write_cache(key, result)
                return result, "live"
            except Exception as exc:
                # Never log image bytes or API keys.
                live_failure_reason = type(exc).__name__
                logger.warning("Gemini extract attempt %d failed: %s", attempt + 1, live_failure_reason)
    elif not api_key or not model:
        live_failure_reason = "missing_config"

    cached = _read_cache(key)
    if cached is not None:
        if live_failure_reason:
            logger.warning("Falling back to cache after live failure (%s)", live_failure_reason)
        return cached, "cache"

    if live_failure_reason:
        logger.warning("Falling back to demo after live failure (%s)", live_failure_reason)
    return demo_result(), "demo"


def extract(
    image_bytes_list: list[bytes],
    transcript: str,
    client: Any | None = None,
) -> UnderstandResult:
    """Extract receipts, people, and payer from receipt images + one sentence."""
    result, _ = extract_with_source(image_bytes_list, transcript, client=client)
    return result
