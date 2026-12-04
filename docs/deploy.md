# Setup and deploy

This is the full guide to running SID locally and deploying it. VPS operations (Caddy block, rollback,
backups, logs) are in [runbook.md](runbook.md) and are not repeated here.

## What you need

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Node and npm
- Docker with Compose (for Postgres, Redis and the full stack)
- A CoinGecko Pro API key (the app runs on an Analyst-plan key). Tests do not need one.
- Optional: a Jupiter API key from portal.jup.ag, for the Jupiter route in the depth panel

## Environment

Copy the template and set the key. The file is read by the backend from `backend/.env`. Never commit it.

```bash
cp .env.example backend/.env   # then set COINGECKO_API_KEY
```

### Variables

"Required" means the app will not start without it. Defaults are those in `backend/app/config.py`
unless the table says otherwise.

| Name | Purpose | Default | Required |
|---|---|---|---|
| `COINGECKO_API_KEY` | CoinGecko Pro key, server-side only | none | yes |
| `CG_BASE_URL` | CoinGecko API base URL | `https://pro-api.coingecko.com/api/v3` | no |
| `CG_RATE_LIMIT_PER_MIN` | App-side call limit per minute (plan allows 500) | `400` | no |
| `CG_MONTHLY_BUDGET` | Monthly call budget for the plan | `500000` | no |
| `CG_SCHEDULED_MONTHLY_CAP` | Monthly cap for scheduled (worker) calls. The default is 30000. **Recommended: `60000`**, because a full watch set puts the estimate at about 23,600 to 32,900 calls a month (see [capability-matrix.md](capability-matrix.md)) | `30000` | no |
| `CG_INTERACTIVE_HOURLY_CAP` | Cap on interactive (page request) calls per hour | `1500` | no |
| `JUPITER_API_KEY` | Jupiter quote-only key, server-side only. Without it the depth panel shows the Jupiter route as unavailable | unset | no |
| `JUPITER_BASE_URL` | Jupiter API base URL | `https://api.jup.ag` | no |
| `JUPITER_RATE_LIMIT_PER_SEC` | Live Jupiter calls per second (the free key allows 1) | `1` | no |
| `CORE_SET_SIZE` | Tokens in the core tracked set | `100` | no |
| `WATCH_REFRESH_CAP` | Most watchlisted non-core tokens refreshed on schedule | `10` | no |
| `DATABASE_URL` | Postgres URL, asyncpg driver | `postgresql+asyncpg://sid:sid@localhost:5432/sid` | no |
| `REDIS_URL` | Redis URL | `redis://localhost:6379/0` | no |
| `PUBLIC_BASE_URL` | Public origin of the site. Must equal the origin users load: it is the URI inside the sign-in message | `http://localhost:3000` | no (set in production) |
| `PUBLIC_DOMAIN` | Host (and port) used in the sign-in message. Hostname only, no scheme | `localhost:3000` | no (set in production) |
| `SIWS_CHAIN_ID` | Chain id in the sign-in message: `mainnet`, `testnet`, `devnet`, `localnet`, `solana:mainnet`, `solana:testnet` or `solana:devnet` | `mainnet` | no |
| `SESSION_TTL_SECONDS` | Session lifetime | `604800` (7 days) | no |
| `ENV` | `dev`, `test` or `prod` | `dev` | no |
| `CLIENT_IP_HEADER` | Header the api trusts for the client IP (rate limiting). `x-forwarded-for` behind the host Caddy; `cf-connecting-ip` if Cloudflare-proxied | `x-forwarded-for` | no |
| `TRUSTED_PROXY_HOSTS` | JSON list of proxies allowed to set that header | `["127.0.0.1", "::1", "172.16.0.0/12"]` | no |

Deployment-only variables (read by `infra/docker-compose.yml`, in `.env.example`):

| Name | Purpose | Default | Required |
|---|---|---|---|
| `POSTGRES_USER`, `POSTGRES_DB` | Postgres container user and database | `sid`, `sid` | no |
| `POSTGRES_PASSWORD` | Postgres container password, URL-safe (`openssl rand -hex 24`). Compose builds `DATABASE_URL` from the `POSTGRES_*` values | placeholder in `.env.example` | yes in production (the deploy script refuses the placeholder) |
| `INTERNAL_API_URL` | Where the Next.js server reaches the api | `http://api:8000` (set by compose) | no |
| `SID_WEB_PORT`, `SID_API_PORT` | Loopback-only host ports published by the stack | `3310`, `8310` | no |
| `IMAGE_TAG` | Image tag; the deploy script sets it to the git sha | `dev` | no |
| `SID_ENV_FILE` | Env file compose loads for api, migrate and postgres | `/opt/sid/.env` | no |

## Local dev, without Docker for the app

Postgres and Redis must be on localhost (the Docker dev stack can provide just those, see below).

```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload   # http://localhost:8000/api/docs
```

```bash
cd frontend
npm install
npm run dev   # http://localhost:3000
```

Run the migrations once against your database, then fill the tracked set with the worker jobs. These make
real CoinGecko calls at scheduled priority:

```bash
cd backend
uv run alembic upgrade head
uv run python scripts/run_job.py refresh_token_registry refresh_core_market refresh_core_onchain
```

The overview and discover pages are empty until the registry and core jobs have run once. Run
`refresh_volume_baselines` as well to fill the daily volume baselines that the volume indicators compare
against (in production the worker runs it daily at 00:30 UTC).

## Docker dev stack

Web and api behind a local proxy on http://localhost:8080 (local machine only):

```bash
docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml up --build -d
docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml run --rm migrate
docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml down   # never add -v unless you mean to delete the database
```

Only the datastores, for backend tests (Postgres on 127.0.0.1:5432, Redis on 6379):

```bash
docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml up -d postgres redis
```

Seed the tracked set inside the stack:

```bash
docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml run --rm worker \
  python -m app.worker.run_job refresh_token_registry refresh_core_market refresh_core_onchain
```

## Tests

CoinGecko is never called by the tests. Unit tests use recorded CoinGecko fixtures
(`backend/tests/fixtures/coingecko/`) and a recorded Jupiter quote, and the end-to-end suite runs
against a stub server (`backend/tests/stub_server.py`) in place of CoinGecko. Both run without a key.

```bash
scripts/check.sh --fast --no-docker   # backend lint, types, tests; migration and OpenAPI drift; SIWS vector drift; frontend tests
scripts/check.sh --fast               # adds gitleaks (uses Docker)
scripts/check.sh                      # adds the frontend production build
scripts/e2e.sh                        # Playwright against a throwaway Docker stack, project sid-e2e on :8090
```

Integration tests need a throwaway database whose name ends in `_test`; they refuse any other name so dev
data is never touched. With the dev stack up, `scripts/check.sh` creates `sid_test` itself. By hand:

```bash
cd backend
TEST_DATABASE_URL=postgresql+asyncpg://sid:sid@127.0.0.1:5432/sid_test uv run pytest -q
```

`scripts/e2e.sh` checks that the api is pointed at the stub, migrates, seeds from the stub and runs the
Playwright specs in `frontend/e2e/`. It never reads `backend/.env` and makes no real CoinGecko calls.

## Production deploy (summary)

Production is a Docker Compose project (`sid`) on a VPS shared with other apps. The host's Caddy owns ports
80 and 443 and proxies `/api/*` to the api and everything else to the web app, both on loopback ports.
Deploys are manual: images are built on the VPS from the checked-out source, with no registry and no CI.

1. Point a DNS `A` record for your hostname at the server.
2. Run `infra/scripts/setup-vps.sh` as the deploy user. It prepares `/opt/sid`, clones the repo and creates
   the env file (mode 600).
3. Fill the env file: `COINGECKO_API_KEY`, `ENV=prod`, `PUBLIC_DOMAIN` (hostname only), `PUBLIC_BASE_URL`
   (`https://<hostname>`), `POSTGRES_PASSWORD`, optionally `JUPITER_API_KEY`, and
   `CG_SCHEDULED_MONTHLY_CAP=60000`. Leave `DATABASE_URL` and `REDIS_URL` alone; compose sets them.
4. Run `infra/scripts/deploy.sh [ref]` from the app directory. It builds the images, runs the migrations,
   starts the stack and waits for `/api/v1/health/ready`. If the new version is not healthy it brings the
   previous one back.
5. Append the SID site block (`infra/caddy/sid.caddy`) to the host Caddyfile, validate, and reload (never
   restart).

Migrations are expand-only, so older images keep working against the current schema. The runbook has the
exact commands, the Caddy steps, rollback, logs, backups and the shared-host safety rules:
[runbook.md](runbook.md).

The live deployment is https://sid.iamphantasm0.xyz.
