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

echo "==> reset rate-limit counters (project sid-e2e only)"
# The e2e redis volume survives between runs, and so does the per-IP report counter (5 per hour,
# keys `rl:report_create:...`), which would fail the report specs on a second run. Only the
# `rl:*` keys of THIS project's redis are deleted; no volume is touched.
"${COMPOSE[@]}" exec -T redis sh -c   'redis-cli --scan --pattern "rl:*" | xargs -r -n 100 redis-cli del >/dev/null'

echo "==> seed a stored v2 report (it must keep opening after the v3 schema)"
"${COMPOSE[@]}" run --rm -T api python - <<'PY'
import asyncio
from datetime import UTC, datetime

from sqlalchemy import select

from app.db import dispose_engine, get_sessionmaker
from app.models import Report

SLUG = "legacy-20261201-aaaaab"
T = "2026-12-01T10:00:00+00:00"
payload = {
    "schema_version": 2,
    "title": "Legacy Token (LEG) research report",
    "subject": {"mint": "LEGacy1111111111111111111111111111111111111", "symbol": "LEG", "name": "Legacy Token"},
    "generated_at": T,
    "data_as_of": T,
    "components_as_of": {"pools": T},
    "methodology_version": "1.2",
    "sources": {"market": "CoinGecko"},
    "values": {"price_usd": 1.0},
    "sections": [
        {"id": "summary", "heading": "Summary", "statements": [{"kind": "analysis", "text": "Legacy summary sentence.", "refs": ["price_usd"]}]},
        {"id": "market", "heading": "Market snapshot", "statements": [{"kind": "fact", "text": "Price is $1.00.", "refs": ["price_usd"]}]},
        {"id": "notes", "heading": "Data notes", "statements": [{"kind": "fact", "text": "This report is analysis of public market data. It is not financial advice.", "refs": []}]},
    ],
}


async def main() -> None:
    async with get_sessionmaker()() as session:
        if (await session.execute(select(Report.id).where(Report.slug == SLUG))).first() is None:
            at = datetime.fromisoformat(T)
            session.add(Report(slug=SLUG, subject_mint=payload["subject"]["mint"], generated_at=at, data_as_of=at, methodology_version="1.2", payload=payload))
            await session.commit()
    await dispose_engine()


asyncio.run(main())
PY

echo "==> seed a recent volume-surge alert for JUP (the watchlist 'Recent changes' spec)"
"${COMPOSE[@]}" run --rm -T api python - <<'PY'
import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.db import dispose_engine, get_sessionmaker
from app.models import Observation

JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"


async def main() -> None:
    now = datetime.now(UTC)
    async with get_sessionmaker()() as session:
        recent = await session.scalar(
            select(Observation.id).where(
                Observation.subject_id == JUP,
                Observation.kind == "alert.volume_surge",
                Observation.observed_at >= now - timedelta(days=5),
            )
        )
        if recent is None:
            session.add(Observation(subject_type="token", subject_id=JUP, kind="alert.volume_surge", observed_at=now - timedelta(hours=1), methodology_version="1.3", source="coingecko", evidence={"volume_vs_median": 2.4, "multiple": 3.4}))
            await session.commit()
    await dispose_engine()


asyncio.run(main())
PY

echo "==> playwright"
cd frontend
BASE_URL="http://localhost:8090" npx playwright test
