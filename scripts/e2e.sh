#!/usr/bin/env bash
# End-to-end tests against a throwaway stack (compose project `sid-e2e`, Caddy on :8090).
# CoinGecko is replaced by backend/tests/stub_server.py (CG_BASE_URL=http://stub:9010/api/v3), so
# this makes ZERO real CoinGecko calls, and backend/.env (the real key) is never read.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

COMPOSE=(docker compose -p sid-e2e
  -f "$ROOT/infra/docker-compose.yml" -f "$ROOT/infra/docker-compose.dev.yml"
  -f "$ROOT/infra/docker-compose.e2e.yml")

cleanup() {
  # NO -v, by policy: we never delete volumes. The e2e volumes (sid-e2e_pgdata, sid-e2e_redisdata,
  # ...) are disposable and have their own names, so leaving them behind is safe; the next run
  # reuses them (migrate and the seed jobs are idempotent).
  "${COMPOSE[@]}" down
}
trap cleanup EXIT

echo "==> up (project sid-e2e)"
"${COMPOSE[@]}" up --build -d --wait

echo "==> verify the stack talks to the stub, not CoinGecko"
base_url="$("${COMPOSE[@]}" exec -T api printenv CG_BASE_URL | tr -d '\r')"
[ "$base_url" = "http://stub:9010/api/v3" ] || { echo "unexpected CG_BASE_URL: $base_url" >&2; exit 1; }

echo "==> migrate"
"${COMPOSE[@]}" run --rm -T migrate

echo "==> seed from the stub"
"${COMPOSE[@]}" run --rm -T api python -m app.worker.run_job \
  refresh_token_registry refresh_core_market refresh_core_onchain refresh_volume_baselines

echo "==> playwright"
cd frontend
BASE_URL="http://localhost:8090" npx playwright test
