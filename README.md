# Solana Intelligence Desk

A Solana token intelligence desk powered by CoinGecko market and on-chain data.

Built for the CoinGecko Long Tail hackathon (1–15 Dec 2026).

## Dev quickstart

Backend (Python 3.12, [uv](https://docs.astral.sh/uv/)):

```bash
cp .env.example backend/.env   # then set COINGECKO_API_KEY
cd backend
uv sync
uv run pytest -q   # unit tests only; integration tests need TEST_DATABASE_URL (see below)
uv run uvicorn app.main:app --reload   # http://localhost:8000/api/docs
```

Frontend (Node, npm):

```bash
cd frontend
npm install
npm run dev   # http://localhost:3000
```

Full stack in Docker (web and api behind a local proxy on http://localhost:8080):

```bash
docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml up --build -d
docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml run --rm migrate
docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml down
```

Integration tests need a throwaway database whose name ends in `_test` (they refuse anything
else, so dev data is never touched). With the dev stack up, `scripts/check.sh` creates `sid_test`
itself; to run them by hand:

```bash
cd backend
TEST_DATABASE_URL=postgresql+asyncpg://sid:sid@localhost:5432/sid_test uv run pytest -q
```

Quality gates (replace CI, run before merging):

```bash
scripts/check.sh --fast   # or without --fast for the frontend build and gitleaks (Docker)
```

Deployment is manual on a shared VPS: see `docs/runbook.md`.

See `docs/architecture.md` for the system overview.

Data provided by [CoinGecko](https://www.coingecko.com/en/api).
