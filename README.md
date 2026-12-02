# Solana Intelligence Desk

A Solana token intelligence desk powered by CoinGecko market and on-chain data.

Built for the CoinGecko Long Tail hackathon (1–15 Dec 2026).

## Dev quickstart

Backend (Python 3.12, [uv](https://docs.astral.sh/uv/)):

```bash
cp .env.example backend/.env   # then set COINGECKO_API_KEY
cd backend
uv sync
uv run pytest -q
uv run uvicorn app.main:app --reload   # http://localhost:8000/api/docs
```

Frontend (Node, npm):

```bash
cd frontend
npm install
npm run dev   # http://localhost:3000
```

See `docs/architecture.md` for the system overview.

Data provided by [CoinGecko](https://www.coingecko.com/en/api).
