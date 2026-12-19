# Hisaab

Photo of receipts + one spoken or typed sentence → expense claim + settlement.
No forms, no dropdowns, no static menus: the backend emits JSON cards from a fixed component registry, and the frontend renders only the cards that need a human decision.

## Quick start (both servers)

```bash
cd hisaab
DEMO_MODE=1 ./run.sh
```

Open **http://localhost:5173** (CORS allows `http://localhost:5173` only).

## Manual run commands

### Backend
```bash
cd hisaab/backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Normal offline demo (fixtures: dinner.json + auto.json)
DEMO_MODE=1 uvicorn app.main:app --reload --port 8000

# Deliberate arithmetic-gate failure demo (dinner_bad.json printed_total 1460.00 + auto.json)
DEMO_MODE=1 DEMO_SCENARIO=bad uvicorn app.main:app --reload --port 8000

# Live Gemini with cache-first (serves disk cache before calling the network)
CACHE_FIRST=1 uvicorn app.main:app --reload --port 8000
```

Interactive API docs: **http://localhost:8000/docs**

### Frontend
```bash
cd hisaab/web
npm install
npm run dev
```

Dev card-renderer preview (no backend required): **http://localhost:5173/?dev=1**

## Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `GEMINI_MODEL` | *(unset)* | Gemini model name for `POST /understand` (never hard-coded) |
| `GEMINI_API_KEY` | *(unset)* | API key for Gemini (keep only in `backend/.env`) |
| `DEMO_MODE` | `0` | `1` skips the network and returns synthetic fixtures |
| `DEMO_SCENARIO` | *(unset)* | With `DEMO_MODE=1`, set `bad` to return `dinner_bad.json` (`1460.00`) |
| `CACHE_FIRST` | `0` | `1` checks `backend/.cache/` before calling Gemini (avoids timeouts offline) |
| `CAP_PER_HEAD` | `400` | Default per-head meals cap (INR) |
| `VITE_API_URL` | `http://localhost:8000` | Backend base URL used by `web/src/api.js` |

## Tests

```bash
cd hisaab/backend
.venv/bin/pytest -q
```

Frontend production build check:

```bash
cd hisaab/web
npm run build
```

## API contract

- `GET /health` → `{"ok": true}` (kept exact for the locked test suite)
- `GET /meta` → `{"ok": true, "demo": bool}` (used by the UI **Demo mode** badge)
- `POST /understand` → multipart `images` (1+ files) + `transcript` → `{"receipts": [...], "people": [...], "payer": str}`
- `POST /claim/preview` → `PreviewRequest` → `Claim`
- `POST /claim/ui` → `PreviewRequest` → `{"claim": Claim, "cards": [Card]}`
- `POST /claim/confirm` → `{"claim": Claim, "excess_handling": "split"|"claim_all"}` → `{"saved": true, "id": str}` (appends to `backend/data/claims.json`)

## Architecture

1. **Extract (LLM)** — `backend/app/llm.py` calls Gemini via `google-genai` with a 10 s timeout, 1 retry, disk cache (`backend/.cache/` keyed by `sha256(images + prompt)`), and fixture fallback. The LLM never computes totals.
2. **Compute (Python)** — `money.py`, `gate.py`, `policy.py`, and `pipeline.py` do all arithmetic in integer paise / `Decimal` from strings: gate check (`items + taxes == printed_total`), meals cap excess (`max(0, meals - people * cap)`), largest-remainder equal split, and greedy net settlements (≤ n−1 transfers). All money in JSON is a two-decimal **string**.
3. **Plan & Render (JSON UI)** — `ui_planner.py` emits ordered cards: `status_banner` (gate failures) → `confirm_card` (if excess > 0) → `claim_summary` → `settlement_list`. `web/src/Render.jsx` maps card names through a fixed `REGISTRY` (`web/src/registry.js`) and renders an `ErrorCard` for any unknown name. Model output is never rendered as HTML.

## 2-minute demo script

1. **0:00–0:20 — Normal demo (`DEMO_MODE=1 ./run.sh`)**: Open `http://localhost:5173`. Point out the **Demo mode** badge (from `GET /meta`), no tabs, no dropdowns, no forms.
2. **0:20–0:45 — Capture**: Click **Add receipts**, pick a synthetic dinner/auto receipt photo. Tap **Use mic** (or type: `"Claim the fest dinner, split it with Sayan and Rishan, put the auto fare under travel"`). Click **Go**.
3. **0:45–1:15 — Decision UI**: Show the uploaded receipt at the top, the `confirm_card` (**Meals are Rs 252.00 over the cap. Split the excess?**), `claim_summary` (`Rs 1380.00` reimbursable, `Rs 252.00` excess), and `settlement_list` (Rishan → me `Rs 84.00`, Sayan → me `Rs 84.00`).
4. **1:15–1:35 — Confirm**: Click **Split excess**, then **Confirm and submit**. Show the saved claim ID (`backend/data/claims.json`).
5. **1:35–2:00 — Gate failure (`DEMO_MODE=1 DEMO_SCENARIO=bad ./run.sh`)**: Re-run with the bad receipt (`printed_total: "1460.00"`). Click **Go** and show the warning `status_banner` rendered **first** because the arithmetic gate caught the mismatch without crashing.
6. **Optional fallback check**: Open `http://localhost:5173/?dev=1` to show the `unknown_widget` card safely rendered as an `ErrorCard`.

## Deploy

- **Backend (container)**: Build and run [backend/Dockerfile](file:///home/anirban/projects/hisaab/hisaab/backend/Dockerfile). No secrets are baked into the image; public instances must run with `DEMO_MODE=1`.
  ```bash
  cd hisaab/backend
  docker build -t hisaab-backend .
  docker run -p 8000:8000 -e DEMO_MODE=1 -e CORS_ORIGINS=https://your-frontend.example.com hisaab-backend
  ```
- **Frontend (static build)**: Build `web/` with `VITE_API_URL` pointing to your deployed backend URL and serve `web/dist/` on any static host.
  ```bash
  cd hisaab/web
  VITE_API_URL=https://your-backend.example.com npm run build
  ```

