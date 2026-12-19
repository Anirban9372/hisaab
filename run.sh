#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

export DEMO_MODE="${DEMO_MODE:-0}"
export DEMO_SCENARIO="${DEMO_SCENARIO:-}"
export CACHE_FIRST="${CACHE_FIRST:-0}"

cleanup() {
  if [[ -n "${BACK_PID:-}" ]]; then kill "$BACK_PID" 2>/dev/null || true; fi
  if [[ -n "${FRONT_PID:-}" ]]; then kill "$FRONT_PID" 2>/dev/null || true; fi
}
trap cleanup EXIT INT TERM

echo "Starting Hisaab backend (DEMO_MODE=$DEMO_MODE, DEMO_SCENARIO=${DEMO_SCENARIO:-normal}, CACHE_FIRST=$CACHE_FIRST)..."
(
  cd "$ROOT_DIR/backend"
  .venv/bin/uvicorn app.main:app --reload --port 8000
) &
BACK_PID=$!

echo "Starting Hisaab frontend on http://localhost:5173 ..."
(
  cd "$ROOT_DIR/web"
  npm run dev -- --port 5173
) &
FRONT_PID=$!

wait "$BACK_PID" "$FRONT_PID"
