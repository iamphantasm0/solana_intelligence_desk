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

## Health

- `GET /api/v1/health/live`: process only.
- `GET /api/v1/health/ready`: Postgres and Redis; used as the deploy gate. Failures return 503 with per-check status and no error detail.
