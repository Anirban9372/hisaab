import json
import os
import threading
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .allocation import allocate, format_paise
from .assignments import parse_assignments
from .llm import UnderstandResult, extract_with_source, is_demo_mode
from .pipeline import build_claim
from .schemas import Claim, PreviewRequest, Receipt
from .ui_planner import plan_cards

load_dotenv()

CLAIMS_PATH = Path(__file__).resolve().parent.parent / "data" / "claims.json"
_CLAIMS_LOCK = threading.Lock()

MAX_IMAGES = 5
MAX_IMAGE_BYTES = 8 * 1024 * 1024
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}

RATE_LIMIT_WINDOW_SECONDS = 60.0
_RATE_LOCK = threading.Lock()
_REQUEST_LOG: dict[str, deque[float]] = defaultdict(deque)


def _rate_limit_per_min() -> int:
    raw = os.getenv("RATE_LIMIT_PER_MIN", "10").strip()
    try:
        value = int(raw)
        return value if value > 0 else 10
    except ValueError:
        return 10


def _cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "http://localhost:5173")
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    return origins or ["http://localhost:5173"]


app = FastAPI(title="Hisaab")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Hisaab-Source"],
)


class ConfirmRequest(BaseModel):
    claim: Claim
    excess_handling: Literal["split", "claim_all"]


class AllocationRequest(BaseModel):
    receipt: Receipt
    people: list[str]
    transcript: str = ""
    assignments: dict[int, list[str]] | None = None


def _check_rate_limit(client_ip: str) -> None:
    """Allow at most RATE_LIMIT_PER_MIN (default 10) /understand requests per minute per client IP."""
    now = time.monotonic()
    cutoff = now - RATE_LIMIT_WINDOW_SECONDS
    limit = _rate_limit_per_min()
    with _RATE_LOCK:
        bucket = _REQUEST_LOG[client_ip]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            raise HTTPException(
                status_code=429,
                detail="Too many requests. Please wait a minute and try again.",
                headers={"Retry-After": str(int(RATE_LIMIT_WINDOW_SECONDS))},
            )
        bucket.append(now)


def _save_claim(payload: ConfirmRequest, path: Path) -> str:
    """Append a confirmed claim to claims.json under a thread lock."""
    with _CLAIMS_LOCK:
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
    request: Request,
    response: Response,
    images: list[UploadFile] = File(default=[]),
    transcript: str = Form(""),
):
    client_ip = request.client.host if request.client else "unknown"
    _check_rate_limit(client_ip)

    if len(images) == 0 and not is_demo_mode():
        raise HTTPException(
            status_code=400,
            detail="At least one receipt image is required.",
        )

    if len(images) > MAX_IMAGES:
        raise HTTPException(
            status_code=413,
            detail=f"At most {MAX_IMAGES} receipt images are allowed.",
        )

    image_bytes_list: list[bytes] = []
    for img in images:
        content_type = (img.content_type or "").split(";")[0].strip().lower()
        if content_type not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(
                status_code=415,
                detail="Only JPEG, PNG, and WebP images are supported.",
            )
        data = await img.read()
        if len(data) > MAX_IMAGE_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Each receipt image must be 8 MB or smaller.",
            )
        image_bytes_list.append(data)

    result, source = extract_with_source(image_bytes_list, transcript)
    response.headers["X-Hisaab-Source"] = source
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


@app.post("/allocate")
def allocate_receipt(req: AllocationRequest):
    try:
        assignments = req.assignments
        if assignments is None:
            assignments = parse_assignments(req.receipt, req.people, req.transcript)
        paise_rows = allocate(req.receipt, req.people, assignments)
        rows = [
            {
                "person": row["person"],
                "pre_tax": format_paise(row["pre_tax"]),
                "tax": format_paise(row["tax"]),
                "total": format_paise(row["total"]),
            }
            for row in paise_rows
        ]
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "assignments": {str(index): names for index, names in assignments.items()},
        "cards": [{"component": "allocation_table", "props": {"rows": rows}}],
    }
