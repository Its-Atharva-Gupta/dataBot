#!/usr/bin/env bash
# Run the click-through against the Docker image (build it first: docker build -t databot:latest .).
# The fake AI listens on the Docker bridge address so the container can reach it.
set -euo pipefail
cd "$(dirname "$0")/.."
BRIDGE=$(docker network inspect bridge -f '{{(index .IPAM.Config 0).Gateway}}')
python3 e2e/fake_llm.py 18555 "$BRIDGE" &
LLM=$!
CID=$(docker run -d --rm -p 8000:8000 --read-only --tmpfs /tmp \
  -e PLANNER_PROVIDER=deepseek -e PLANNER_MODEL="fake-llm (test)" -e SUMMARY_PROVIDER=deepseek -e SUMMARY_MODEL="fake-llm (test)" \
  -e DEEPSEEK_API_KEY=test -e DEEPSEEK_BASE_URL="http://$BRIDGE:18555/v1" databot:latest)
trap 'docker stop $CID >/dev/null 2>&1 || true; kill $LLM 2>/dev/null || true' EXIT
for _ in $(seq 1 40); do curl -sf http://localhost:8000/api/health >/dev/null && break; sleep 0.5; done
uv run --quiet --with playwright python e2e/click_through.py http://localhost:8000
