#!/usr/bin/env bash
# Build the front end, start the fake AI and the app, run the click-through, stop both.
# Needs: node/npm, uv. Playwright and its Chromium are fetched by uv on first run.
set -euo pipefail
cd "$(dirname "$0")/.."
APP_PORT=${APP_PORT:-8000}
LLM_PORT=${LLM_PORT:-18555}

(cd frontend && npm run build >/dev/null)

python3 e2e/fake_llm.py "$LLM_PORT" &
LLM=$!
(
  cd backend
  PLANNER_PROVIDER=deepseek PLANNER_MODEL="fake-llm (test)" SUMMARY_PROVIDER=deepseek SUMMARY_MODEL="fake-llm (test)" \
  DEEPSEEK_API_KEY=test DEEPSEEK_BASE_URL="http://127.0.0.1:$LLM_PORT/v1" \
  exec uv run uvicorn app.main:app --port "$APP_PORT"
) &
APP=$!
trap 'kill $APP $LLM 2>/dev/null || true' EXIT

for _ in $(seq 1 40); do curl -sf "http://localhost:$APP_PORT/api/health" >/dev/null && break; sleep 0.5; done
uv run --quiet --with playwright python e2e/click_through.py "http://localhost:$APP_PORT"
