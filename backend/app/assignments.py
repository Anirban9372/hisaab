"""Resolve spoken item-sharing instructions into validated item indexes."""

import json
import os
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types
from pydantic import BaseModel

from .schemas import Receipt

FIXTURE_PATH = Path(__file__).resolve().parent.parent / "fixtures" / "allocation.json"


class ItemAssignment(BaseModel):
    item_index: int
    people: list[str]


class AssignmentResult(BaseModel):
    assignments: list[ItemAssignment]


def validate_assignments(
    result: AssignmentResult, receipt: Receipt, people: list[str]
) -> dict[int, list[str]]:
    """Reject duplicate, unknown, or out-of-range assignment data."""
    assignments: dict[int, list[str]] = {}
    for entry in result.assignments:
        if entry.item_index < 0 or entry.item_index >= len(receipt.items):
            raise ValueError(f"Item index {entry.item_index} is out of range")
        if entry.item_index in assignments:
            raise ValueError(f"Duplicate item index {entry.item_index}")
        if not entry.people or len(set(entry.people)) != len(entry.people):
            raise ValueError(f"Invalid people for item index {entry.item_index}")
        if not set(entry.people) <= set(people):
            raise ValueError(f"Unknown person for item index {entry.item_index}")
        assignments[entry.item_index] = entry.people
    return assignments


def _prompt(receipt: Receipt, people: list[str], transcript: str) -> str:
    items = [{"item_index": i, "name": item.name} for i, item in enumerate(receipt.items)]
    return (
        "Map only explicit item-sharing instructions to item indexes and exact names. "
        "Do not infer an assignment for unmentioned items. Return an empty assignments list if none.\n"
        f"People: {json.dumps(people)}\nItems: {json.dumps(items)}\n"
        f"Sentence: {transcript}"
    )


def parse_assignments(
    receipt: Receipt,
    people: list[str],
    transcript: str,
    client: Any | None = None,
) -> dict[int, list[str]]:
    """Use Gemini's JSON schema output to map sentence instructions to items."""
    if os.getenv("DEMO_MODE", "0").strip() == "1":
        result = AssignmentResult.model_validate_json(FIXTURE_PATH.read_text(encoding="utf-8"))
        return validate_assignments(result, receipt, people)

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", "").strip()
    if client is None:
        if not api_key or not model:
            raise ValueError("Assignment parsing needs Gemini configuration or DEMO_MODE=1")
        client = genai.Client(api_key=api_key)
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_json_schema=AssignmentResult.model_json_schema(),
        http_options=types.HttpOptions(timeout=10_000),
    )
    response = client.models.generate_content(
        model=model,
        contents=_prompt(receipt, people, transcript),
        config=config,
    )
    result = AssignmentResult.model_validate_json(response.text or "")
    return validate_assignments(result, receipt, people)
