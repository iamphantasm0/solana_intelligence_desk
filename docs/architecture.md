# Architecture

SID is a Next.js web app, a FastAPI API, an arq worker, Postgres and Redis, behind the host's Caddy.
CoinGecko is the only market-data source. Jupiter is used for price quotes only.

```mermaid
flowchart LR
  B[Browser] -->|HTTPS| C[host Caddy :443]
  C -->|/api/*| API[api: FastAPI]
  C -->|everything else| WEB[web: Next.js]
  WEB -->|SSR fetch, internal| API
  W[worker: arq cron jobs] --> CG
  API --> CG
  subgraph CG [CoinGecko access layer]
    CF[cached_fetch + rate limiter] --> BG[BudgetGuard]
  end
  BG --> CGAPI[(CoinGecko Pro API)]
  CF <--> R[(Redis: cache, budgets, nonces, sessions)]
  API --> PG[(Postgres)]
  W --> PG
  API --> JUP[Jupiter client + pacer] --> JAPI[(Jupiter quote API)]
```

Text form:

```
 Browser --HTTPS--> host Caddy :443
                      |  /api/* -> api  (FastAPI :8000)
                      |  /*     -> web  (Next.js standalone :3000)
                      |            SSR fetch http://api:8000/api
 worker (arq, api image)   migrate (one-shot alembic)
 postgres:16 (volume)      redis:7
 api + worker --> cached_fetch --> BudgetGuard --> CoinGecko Pro API
 api          --> Jupiter client (quote only, paced) --> Jupiter
```

## Services

- **Host Caddy**: TLS termination and routing, owned by the VPS rather than this repo's compose project. `/api/*` goes to the API, everything else to the web app. Its site block is in `infra/caddy/sid.caddy`; see `docs/runbook.md`.
- **web**: Next.js (App Router, standalone output). Server-side rendering calls the API over the compose network. It sends a Report-Only Content-Security-Policy with a per-request nonce.
- **api**: FastAPI. Serves normalised views only; no raw CoinGecko pass-through. The CoinGecko and Jupiter keys never leave the server.
- **worker**: arq cron jobs (same image as the API). They refresh the core set (100 tokens) and the watch set, the token registry, the daily volume baselines and the watchlist alerts.
- **migrate**: one-shot Alembic migration run before each deploy. Migrations are expand-only, so an older image runs against a newer schema.
- **postgres**: tokens, volume baselines, liquidity snapshots, trade events, observations, reports, users, wallets and watchlist items.
- **redis**: CoinGecko response cache with max-stale windows, the rate limiter, budget counters, tracked sets, SIWS nonces and sessions, the Jupiter quote cache and pacer.

## Data flow

1. The worker (scheduled) and the API (on a page request, interactive) ask `CoinGeckoClient` for an endpoint.
2. `cached_fetch` (`backend/app/coingecko/cache.py`) returns a fresh Redis hit, or fetches under a lock. Scheduled refreshes pass `force=True` and skip the fresh check.
3. Before a live call, `BudgetGuard` (`backend/app/coingecko/ratelimit.py`) reserves one call from the scheduled or the interactive budget, and the shared limiter paces calls under the plan's per-minute limit.
4. Parsed results are stored: market rows and baselines in Postgres, raw responses in Redis. Wallet trades are stored as `trade_events`. The overview and alerts read what the worker stored.
5. The API turns stored and cached data into normalised responses with `as_of` and `stale` on every value. Next.js renders them.

## Jupiter quotes

`backend/app/jupiter/client.py` makes one kind of request: `GET /swap/v2/order` without a `taker`, so Jupiter returns a quote and `transaction: null`. Nothing in SID builds, signs or sends a swap. A Redis-backed pacer (`JupiterPacer`) spaces live calls at `JUPITER_RATE_LIMIT_PER_SEC` across all API processes. Quotes are cached under the `jupiter_quote` policy. Jupiter calls do not spend CoinGecko budget. Without `JUPITER_API_KEY` the depth panel reports the Jupiter route as unavailable and still shows the pool model.

## Sign-in sessions (SIWS)

`POST /api/v1/auth/nonce` issues a Sign-In With Solana input and stores it in Redis for 300 s. `POST /api/v1/auth/verify` checks the wallet's signature (`backend/app/auth/siws.py`), checks the server policy (`policy.py`), consumes the nonce once, and creates a session. The session is a Redis record keyed by the hash of an opaque `sid` cookie (HttpOnly, Secure, SameSite=Lax, 7 days by default). See `docs/solana-integration.md`.

## Observations and reports

- **`observations`** is append-only: rows are inserted and never updated (the model has no update path). Each row has a subject, a kind (for example `wallet.tag.accumulator` or `alert.volume_surge`), an optional value, a window, a time and the methodology version in force. Alerts and wallet tags are written here.
- **Reports** are built by a pure function from one bundle of data (no I/O, no clock) and stored immutably as a JSON payload with a `schema_version`. Version 1 is the first layout, 2 adds a Summary section, 3 adds wallet and depth sections and an evidence list. Older payloads stay valid and are never rewritten. The share page and its og:image render from the stored payload.

## CoinGecko caching and rate limits

Every CoinGecko call goes through `cached_fetch` (`backend/app/coingecko/cache.py`). Each endpoint has a fresh TTL and a maximum stale age (`backend/app/coingecko/policies.py`). A cache miss fetches under a Redis lock. When the upstream or a quota refuses, the last value is served with `stale: true` until it passes the maximum stale age. On-chain token, token-pools and pool data are fresh for 60 s and usable as stale for 2 h.

Limits, from the narrowest to the widest:

- **READ**: 120 requests a minute per client IP on every read route.
- **Upstream misses**: 20 interactive cache misses a minute per client IP (`UPSTREAM_MISS`). Only the request that wins the fetch lock is charged. Over the limit, a stale value is served if there is one. Otherwise a token-detail part shows as unavailable, and a route that depends on that single call returns 429. **Exempt:** the token detail, pools and chart routes for a token in the core or watch set. The route checks this with one primary-key lookup and sets the `upstream_miss_exempt` flag for that request only. Unknown mints, search and pool pages are still charged, because random mints are the abuse case this limit exists for.
- **Global interactive budget**: `CG_INTERACTIVE_HOURLY_CAP` (1,500 an hour) and the monthly interactive cap (`BudgetGuard`). These apply to every interactive call, exempt ones included.
- **CoinGecko rate**: a shared limiter at `CG_RATE_LIMIT_PER_MIN` (400) calls a minute, below the plan's 500.

## Health

- `GET /api/v1/health/live`: process only.
- `GET /api/v1/health/ready`: Postgres and Redis; used as the deploy gate. Failures return 503 with per-check status and no error detail.
