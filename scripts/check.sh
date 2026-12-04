#!/usr/bin/env bash
# Local quality gates (replaces CI). Stops on the first failure.
#
# Usage: scripts/check.sh [--fast] [--no-docker]
#   --fast       skip the frontend build and gitleaks
#   --no-docker  skip gitleaks (it runs in Docker)
set -euo pipefail

FAST=0
NO_DOCKER=0
for arg in "$@"; do
  case "$arg" in
    --fast) FAST=1 ;;
    --no-docker) NO_DOCKER=1 ;;
    -h | --help)
      sed -n '2,6p' "$0"
      exit 0
      ;;
    *)
      echo "unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

STEP=0
step() {
  STEP=$((STEP + 1))
  printf '\n==> [%d] %s\n' "$STEP" "$*"
}

db_up() {
  (exec 3<>/dev/tcp/127.0.0.1/5432) >/dev/null 2>&1
}

COMPOSE=(docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml)

# Integration tests run against a separate throwaway database (never the dev data in `sid`).
# The init script only runs on a fresh volume, so create it here when it is missing.
ensure_test_db() {
  command -v docker >/dev/null 2>&1 || return 0
  "${COMPOSE[@]}" exec -T postgres true >/dev/null 2>&1 || return 0
  "${COMPOSE[@]}" exec -T postgres psql -U sid -d postgres -tc     "SELECT 1 FROM pg_database WHERE datname='sid_test'" | grep -q 1     || "${COMPOSE[@]}" exec -T postgres createdb -U sid -O sid sid_test
}

# --- backend ---------------------------------------------------------------------------
export COINGECKO_API_KEY="${COINGECKO_API_KEY:-ci-dummy}"
export ENV=test

step "backend: uv sync --frozen"
(cd backend && uv sync --frozen)

step "backend: ruff check"
(cd backend && uv run ruff check app tests migrations)

step "backend: ruff format --check"
(cd backend && uv run ruff format --check app tests migrations)

step "backend: mypy"
(cd backend && uv run mypy app)

step "backend: pytest"
if db_up; then
  ensure_test_db
  echo "127.0.0.1:5432 answers: running integration tests too (database sid_test)"
  (cd backend && TEST_DATABASE_URL="postgresql+asyncpg://sid:sid@127.0.0.1:5432/sid_test" uv run pytest -q)
else
  echo "127.0.0.1:5432 not answering: integration tests will be skipped"
  echo "(start the datastores: docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml up -d postgres redis)"
  (cd backend && uv run pytest -q)
fi

# --- migrations / contract -------------------------------------------------------------
step "migration lint"
if command -v python3 >/dev/null 2>&1 && python3 -c '' >/dev/null 2>&1; then
  python3 backend/scripts/lint_migrations.py backend/migrations/versions
else
  python backend/scripts/lint_migrations.py backend/migrations/versions
fi

step "OpenAPI drift"
OPENAPI_TMP="$(mktemp)"
trap 'rm -f "$OPENAPI_TMP"' EXIT
(cd backend && uv run python scripts/export_openapi.py "$OPENAPI_TMP")
if ! diff -u frontend/src/lib/api/openapi.json "$OPENAPI_TMP"; then
  echo "frontend/src/lib/api/openapi.json is out of date. Run:" >&2
  echo "  cd backend && uv run python scripts/export_openapi.py ../frontend/src/lib/api/openapi.json" >&2
  exit 1
fi

# --- frontend --------------------------------------------------------------------------
step "frontend: npm ci"
(cd frontend && npm ci)

step "SIWS reference vectors drift"
VECTORS_TMP="$(mktemp)"
trap 'rm -f "$OPENAPI_TMP" "$VECTORS_TMP"' EXIT
(cd frontend && npm run --silent siws:vectors -- "$VECTORS_TMP" >/dev/null)
if ! diff -u --strip-trailing-cr backend/tests/fixtures/siws_vectors.json "$VECTORS_TMP"; then
  echo "backend/tests/fixtures/siws_vectors.json is out of date. Run: cd frontend && npm run siws:vectors" >&2
  exit 1
fi

step "frontend: lint"
(cd frontend && npm run lint)

step "frontend: typecheck"
(cd frontend && npm run typecheck)

step "frontend: test"
(cd frontend && npm test --if-present)

if [ "$FAST" -eq 1 ]; then
  echo
  echo "--fast: skipping frontend build and gitleaks"
else
  step "frontend: build"
  (cd frontend && npm run build)

  # --- secrets scan ------------------------------------------------------------------
  if [ "$NO_DOCKER" -eq 1 ]; then
    echo
    echo "--no-docker: skipping gitleaks"
  else
    step "gitleaks (git history)"
    MSYS_NO_PATHCONV=1 docker run --rm \
      -v "$ROOT:/repo" -w /repo \
      -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e GIT_CONFIG_VALUE_0=/repo \
      ghcr.io/gitleaks/gitleaks:v8.30.1 \
      git --config .gitleaks.toml --redact -v
  fi
fi

printf '\nAll checks passed.\n'
