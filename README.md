# Hisaab

Photo + one sentence -> expense claim and settlement. The interface appears only for items needing a decision.

## Run (backend)
    cd backend
    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    pytest                       # red until you implement money, gate, policy, pipeline
    uvicorn app.main:app --reload   # then open http://localhost:8000/docs

## Layout
- backend/app/schemas.py   data contract (done)
- backend/app/money.py, gate.py, policy.py, pipeline.py   core logic (implement; tests are the spec)
- backend/app/main.py      API (done)
- web/                     frontend (teammate)
