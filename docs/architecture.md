# Architecture

```
 Browser --HTTPS--> Cloudflare (DNS/proxy, Full-strict)
                        |
                  VPS  Caddy :443 (Origin CA cert)
                        |  /api/* -> api  (FastAPI :8000)
                        |  /*     -> web  (Next.js standalone :3000)
                        |              SSR fetch http://api:8000/api
                        |  worker (arq; api image)   migrate (one-shot alembic)
                        |  postgres:16 (volume)      redis:7 (cache/jobs/sessions)
 api + worker --> CoinGecko Pro API (limiter + max-stale cache + budget guards)
```

## Components

- **Caddy**: TLS termination and routing. `/api/*` goes to the API, everything else to the web app.
- **web**: Next.js (App Router, standalone output). Server-side rendering calls the API internally.
- **api**: FastAPI. Serves normalised views only; no raw CoinGecko pass-through. The API key never leaves the server.
- **worker**: arq jobs (same image as the API) that refresh the core and watch token sets on schedule.
- **migrate**: one-shot Alembic migration run before each deploy; schema changes are expand-only.
- **postgres**: tokens, volume baselines, reports, users and watchlists.
- **redis**: CoinGecko response cache with max-stale windows, rate limiter and budget counters, tracked sets, nonces and sessions.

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
