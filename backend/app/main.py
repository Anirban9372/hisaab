from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .pipeline import build_claim
from .schemas import Claim, PreviewRequest

app = FastAPI(title="Hisaab")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/claim/preview", response_model=Claim)
def preview(req: PreviewRequest):
    return build_claim(req.receipts, req.people, req.payer, req.cap_per_head)
