import hashlib
import json
import logging
import os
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


def _call_model(
    client: Any,
    model: str,
    image_bytes_list: list[bytes],
    prompt: str,
    timeout_ms: int = 10_000,
) -> UnderstandResult:
    """Run one multimodal Gemini request and validate the JSON response."""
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
    return UnderstandResult.model_validate_json(raw_text)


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
                result = _call_model(client, model, image_bytes_list, prompt)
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
