# Declared third-party and pre-existing material

## Pre-existing scaffold
- Starter scaffold: FastAPI app skeleton, Pydantic schemas (`backend/app/schemas.py`), locked pytest suite (`test_api.py`, `test_gate.py`, `test_money.py`, `test_pipeline.py`, `test_policy.py`), and synthetic fixtures (`dinner.json`, `auto.json`). Prepared before the event with the organisers' permission; contained no receipt-reading, UI, or LLM logic.

## Backend libraries (Python, `backend/requirements.txt`)
- `fastapi` — HTTP API framework.
- `uvicorn[standard]` — ASGI server to run FastAPI.
- `pydantic` — Request/response schema validation and JSON Schema generation.
- `python-multipart` — Multipart file upload parsing for `POST /understand`.
- `google-genai` — Official Gemini SDK for multimodal receipt extraction.
- `python-dotenv` — Loads environment variables from `backend/.env`.
- `pytest` — Test runner.
- `httpx` — HTTP client required by FastAPI `TestClient`.

## Frontend libraries (`web/package.json`)
- `react` — Component rendering for the fixed card registry.
- `react-dom` — DOM mounting for React.
- `vite` — Dev server and production bundler.
- `@vitejs/plugin-react` — React plugin for Vite.

## AI coding tools used during development
- Antigravity (coding agent used to implement Phases 1–5 following `AGENTS.md` and `Hisaab_Master_Build_Prompt.md`).

Visual design (colour tokens, layout and styling ideas) adapted from the teammate's earlier project Hisaab-personal, commit 6b9fea8. No code or logic copied.
