import json
import os
import uuid
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .llm import UnderstandResult, extract, is_demo_mode
from .pipeline import build_claim
from .schemas import Claim, PreviewRequest
from .ui_planner import plan_cards

load_dotenv()

CLAIMS_PATH = Path(__file__).resolve().parent.parent / "data" / "claims.json"

app = FastAPI(title="Hisaab")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ConfirmRequest(BaseModel):
    claim: Claim
    excess_handling: Literal["split", "claim_all"]


def _save_claim(payload: ConfirmRequest, path: Path) -> str:
    """Append a confirmed claim to a JSON file and return its generated id."""
    path.parent.mkdir(parents=True, exist_ok=True)
    existing: list[dict] = []
    if path.exists():
        existing = json.loads(path.read_text(encoding="utf-8"))
    claim_id = uuid.uuid4().hex[:8]
    existing.append(
        {
            "id": claim_id,
            "excess_handling": payload.excess_handling,
            "claim": payload.claim.model_dump(mode="json"),
        }
    )
    path.write_text(json.dumps(existing, indent=2), encoding="utf-8")
    return claim_id


@app.get("/health")
def health():
    # Kept as {"ok": True} because locked tests/test_api.py asserts that exact dict.
    return {"ok": True}


@app.get("/meta")
def meta():
    return {"ok": True, "demo": is_demo_mode()}


@app.post("/understand", response_model=UnderstandResult)
async def understand(
    images: list[UploadFile] = File(...),
    transcript: str = Form(""),
):
    image_bytes_list = [await img.read() for img in images]
    result = extract(image_bytes_list, transcript)
    return result.model_dump(mode="json")


@app.post("/claim/preview", response_model=Claim)
def preview(req: PreviewRequest):
    return build_claim(req.receipts, req.people, req.payer, req.cap_per_head)


@app.post("/claim/ui")
def claim_ui(req: PreviewRequest):
    claim = build_claim(req.receipts, req.people, req.payer, req.cap_per_head)
    return {"claim": claim.model_dump(mode="json"), "cards": plan_cards(claim)}


@app.post("/claim/confirm")
def claim_confirm(req: ConfirmRequest):
    claim_id = _save_claim(req, CLAIMS_PATH)
    return {"saved": True, "id": claim_id}
