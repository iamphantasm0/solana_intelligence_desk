# Solana Intelligence Desk — Development & Deployment Plan (rev 3)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. This is the **master plan**: it fixes the architecture, contracts, scope tiers and task order. At the start of each phase, expand that phase's tasks into a TDD step plan at `docs/superpowers/plans/2026-12-XX-phase-N-<name>.md` (writing-plans skill), using the Interfaces and test names given here.

**Goal:** Ship one polished, publicly deployed research workflow on CoinGecko market and on-chain data before 15 Dec 2026: overview → find unusual volume → token research (price, liquidity, pools, indicators) → shareable research report. Add wallet-verified watchlists once that workflow works end to end.

**Architecture:** A Next.js (App Router, TS) frontend and a FastAPI backend sit behind one origin served by the host Caddy (`/api/*` → FastAPI, everything else → Next.js). FastAPI is the only CoinGecko caller. It uses a rate-limited, Redis-cached client with **per-endpoint maximum stale ages**. One arq worker keeps a capped tracked-token dataset fresh. PostgreSQL stores the registry, volume baselines, reports and users. Everything runs in Docker Compose (project `sid`) on a shared VPS, behind the host Caddy with automatic HTTPS.

**Tech Stack:** Python 3.12, npm (pnpm not installed), uv, FastAPI, Pydantic v2, SQLAlchemy 2 async + asyncpg, Alembic, redis-py asyncio, arq, httpx, PyNaCl (libsodium) + base58, structlog, pytest + pytest-asyncio + respx + fakeredis. Node 22, Next.js (current stable), TS strict, Tailwind + shadcn/ui, TanStack Query, lightweight-charts, @solana/wallet-adapter + `@solana/wallet-standard-util` + `@solana/wallet-standard-features`, openapi-typescript, Vitest + RTL, Playwright. PostgreSQL 16, Redis 7, Caddy 2 (host), Docker Compose, local `scripts/check.sh` gates.

**Spec:** `init.md` (§ references below).

---

## Context

The repo holds only `init.md`. The hackathon runs 1–15 Dec 2026 and today is 2 Dec, so there are **13 days** for one developer working with Claude. Fixed constraints: FastAPI + Next.js + Postgres + Redis, no separate Node backend, everything on the VPS. Analyst key, VPS and domain are ready.

Rev 2 narrowed scope to one demo workflow. Rev 3 addresses the second review:

- correct SIWS verification design
- a hard-capped scheduled universe and budget
- per-endpoint stale limits
- single-snapshot reports
- source-consistent volume baselines
- a lighter Phase 0
- safer health, backup, CSP and rollback

**The first action is Task 0.1 (endpoint spike), not scaffolding.**

**Rev 3.1 (2 Dec): shared-VPS / manual-deploy changes.**

- No GitHub Actions for now: workflows are parked in `infra/deferred/github-actions/` and the same gates run locally via `scripts/check.sh`.
- Deploys are manual: SSH to the VPS, pull, run `infra/scripts/deploy.sh`. Images are built on the VPS; no GHCR or registry.
- The VPS is shared with a live app (Cypra). SID binds only `127.0.0.1:3310` (web) and `127.0.0.1:8310` (api), uses project `sid` in `/opt/sid`, and caps container memory.
- The compose caddy service and Cloudflare Origin cert are gone. The host Caddy (systemd) gets an appended site block (`infra/caddy/sid.caddy`) via a documented backup, validate and reload procedure. It is never restarted.

## The demo spine (everything serves this)

1. Open the Solana ecosystem overview.
2. Spot a token with unusual trading volume.
3. Open its research page.
4. Inspect price history, liquidity and DEX pools.
5. Read 4 documented market-quality indicators.
6. Generate a research report with facts and analysis clearly separated.
7. Share the report link with someone who is not signed in.

**Milestone "Demo-ready" = this spine working in production by end of Wed 10 Dec.**

## Scope tiers

| Tier | Items |
|---|---|
| **Must ship** | Overview (SOL, ecosystem stats, gainers/losers, trending pools, unusual volume) · Discovery (search by name, symbol or mint; ranked sortable table) · Token research page (metadata, price/volume chart, liquidity, pools table) · Simple pool page · 4 indicators · Token research report + public share page · CoinGecko attribution · VPS deployment with CI/CD · README / docs / video |
| **Should ship** (11 Dec, after Demo-ready) | Wallet sign-in (standard SIWS) + watchlist (§3.4, P1 item 6, §13 criteria 5–6) · Recent trades widget |
| **Cut if behind** / stretch | Compare · Categories · Daily ecosystem report · OG image generation (static meta tags only) · Pool candlesticks · Load testing · Full a11y audit · Extended wallet features · Off-chain-message sign-in support |
| **Out of scope** (§5) | Swaps, trading, bots, PnL, explorer, social, AI agent, multi-chain, alerts |

Wallet sign-in is required by `init.md`. It is "should ship" only in order: it is an isolated module with its own day, so it can't block the demo.

## Decisions locked

| Decision | Choice |
|---|---|
| Canonical token key | Solana **mint address**. `coingecko_id` is nullable enrichment. |
| Origin | Single domain, Caddy path routing, no CORS, same-origin HttpOnly cookie |
| Jobs | arq (Redis cron), same image as api. The worker container is added when the first job exists (Task 1.3). |
| Scheduled universe | **Core set:** exactly 100 mints, the top 100 of `solana-ecosystem` by market cap, with SOL forced in (if absent it replaces rank 100). **Watch set:** distinct watchlisted mints not in core, capped at `WATCH_REFRESH_CAP=50` (most-watched, then most recent). **Hard cap 150.** Watchlisted mints beyond the cap are refreshed on demand only (normal cache). |
| Refresh policy | Core: market rows every 5 min, on-chain every 10 min. Watch: both every 30 min. Baselines: daily for core + watch. |
| History | No snapshot tables. Only `volume_baselines`, for indicator 1. |
| Indicators | 4: volume vs 7-day median · DEX volume/liquidity · top-pool liquidity share · 24h buy/sell ratio |
| Volume sources | **Never mixed.** `coingecko_aggregate` (all markets) for CoinGecko-listed tokens and `onchain_top_pool` (one pinned GeckoTerminal pool, 24 h value and candles from the same pool) for unlisted ones. The source is stored with every baseline and shown in the UI. |
| Reports | One workflow: on-demand token report built from **one normalised data bundle**. Stores exact values, per-component `as_of`, source refs and `methodology_version`. Immutable: never re-fetched or mutated. |
| Wallet auth | Standard SIWS (Wallet Standard `solana:signIn`, `signMessage` fallback). **Python verifier that ports `verifySignIn`** from `@solana/wallet-standard-util`, plus server policy checks, **conformance-tested in CI against reference-generated vectors**. Accepted format: plain SIWS UTF-8 text only. Off-chain message envelopes are rejected with a specific code. |
| API types | Generated from FastAPI OpenAPI, drift check in CI |
| TLS | Host Caddy automatic HTTPS on a shared VPS (no certs managed by SID) |
| Migrations | **Expand-only** during the hackathon (add tables, nullable columns, indexes). No drops or renames, so any image from the last 3 deploys runs against the current schema and rollback stays safe. |

### Why a Python SIWS port rather than a Node verification service

You ruled out a separate Node backend, and the reference `verifySignIn` covers only part of the job anyway. It checks:

- the address matches the public key
- the plain-text SIWS message parses
- each field equals the server-supplied input
- the signed bytes equal the canonically rebuilt text
- the strict ed25519 signature

It does **not** check nonce single-use, expiry, chain policy, or off-chain envelopes, which it simply fails to parse. Those policy checks must live in the backend regardless. Porting the ~80 lines of comparison logic to Python and proving parity with vectors generated by the reference library gives the same guarantee with no extra service and no internal trust boundary.

## Global Constraints

- CoinGecko Pro base `https://pro-api.coingecko.com/api/v3`, header `x-cg-pro-api-key`. The key lives only in server `.env`. It is never in the repo, CI, frontend bundle, logs or responses (§7, §11).
- On-chain network id `solana`. SOL = CoinGecko id `solana` = wSOL mint `So11111111111111111111111111111111111111112`.
- Analyst plan: 500 calls/min, 500,000 calls/month. The app limiter uses `CG_RATE_LIMIT_PER_MIN=400`. Scheduled calls have their own enforced monthly cap, `CG_SCHEDULED_MONTHLY_CAP=30000`, which interactive traffic can never consume (interactive stops at 98% of the budget minus that cap), and interactive calls also have an hourly cap, `CG_INTERACTIVE_HOURLY_CAP=1500`.
- No raw pass-through proxy to CoinGecko. Only normalised views. Canonical rate limits are in the API contract.
- "Data provided by CoinGecko" with link and logo on every page with its data ([attribution guide](https://brand.coingecko.com/resources/attribution-guide)). On-chain widgets add "On-chain data via GeckoTerminal (CoinGecko API)".
- Indicators are labelled **Analysis**, defined on `/methodology` (`METHODOLOGY_VERSION = "1.0"`), and never safety or investment signals (§6.3). Footer reads "Not financial advice".
- Payloads carry `as_of` (UTC ISO-8601) and `stale: bool`. Data past its endpoint's max stale age is **not served as values**: the field becomes `null` with reason `data_unavailable`. Null numerics render as `—`.
- ruff + mypy on `backend/app`. TS `strict`. Conventional Commits. PR → main; local `scripts/check.sh` gates before merge, manual deploy.

## Review Focus

1. **On-chain-only or listed-without-Solana-platform token** → page renders on-chain data with the notice "Market-cap data not available from CoinGecko". → `test_token_detail_onchain_only` (1.4), Playwright `onchain-only token renders with notice` (2.3).
2. **Null, `"0"` or string numerics; zero pools or liquidity** → `Metric{value:null, reason}`, never errors, `NaN` or `Infinity`. → `test_normalise_handles_null_and_string_numbers` (1.3), `test_metrics_zero_liquidity_returns_none` (3.1), `format.test.ts` (2.1).
3. **Upstream outage of different lengths** → within max stale age, serve with `stale:true` and an "as of" badge. Beyond it, `data_unavailable` and no old numbers shown as current. Never leak bodies or the key. → `test_serves_stale_within_max_age`, `test_stale_beyond_max_age_not_served`, `test_key_never_in_error_response` (1.2), `test_overview_sections_unavailable_when_rows_too_old` (1.4).
4. **Malformed input** (non-base58 mint, emoji or 100-char search, `per_page=10000`) → 422 with zero upstream calls. → `test_invalid_address_no_upstream_call`, `test_pagination_bounds` (1.4/1.5).
5. **Wallet sign-in abuse or failure** (replayed or expired nonce, wrong domain or URI or chain, key/address mismatch, off-chain envelope, concurrent double-submit, user rejection) → 401 with a specific code. The nonce is consumed only on success, atomically. → conformance and policy tests in Task 5.1, rejection test in 5.2.

---

## Architecture

```
 Browser ──HTTPS──► host Caddy (systemd, automatic HTTPS, shared VPS)
                        │  /api/* ──► 127.0.0.1:8310     /* ──► 127.0.0.1:3310
                  VPS ┌─▼── compose project `sid` (loopback ports only) ───────┐
                      │  api  (FastAPI :8000)                                    │
                      │  web  (Next.js standalone :3000)                         │
                      │               └─ SSR fetch http://api:8000/api           │
                      │  worker (arq; api image)   migrate (one-shot alembic)    │
                      │  postgres:16 (volume)      redis:7 (cache/jobs/sessions) │
                      └──────────────────────────────────────────────────────────┘
 api + worker ──► CoinGecko Pro API (limiter + max-stale cache + budget guards)
```

### Repository layout

```
backend/  pyproject.toml uv.lock Dockerfile alembic.ini migrations/
  app/ main.py config.py db.py redis.py
       models/      token.py volume_baseline.py report.py user.py
       coingecko/   client.py ratelimit.py cache.py policies.py raw.py
       domain/      schemas.py
       services/    registry.py tracked.py overview.py discovery.py tokens.py pools.py search.py bundle.py
       analytics/   metrics.py
       reports/     builder.py narrative.py
       auth/        siws.py policy.py sessions.py deps.py     (Should ship)
       api/         limits.py  v1/ health overview tokens pools search reports auth watchlist
       worker/      settings.py jobs.py
  scripts/ capture_fixtures.py
  tests/   unit/ integration/ fixtures/{coingecko/,siws_vectors.json} stub_server.py
frontend/ src/app/ src/components/ src/lib/api/ scripts/gen-siws-vectors.ts tests/ e2e/ Dockerfile
infra/    docker-compose.yml docker-compose.dev.yml Caddyfile.dev caddy/sid.caddy scripts/{setup-vps,deploy,backup}.sh deferred/github-actions/
docs/     architecture.md coingecko-integration.md solana-integration.md methodology.md runbook.md superpowers/plans/
scripts/  check.sh
README.md .env.example .gitignore .gitleaks.toml
```

### Data model (PostgreSQL)

| Table | Key columns | Notes |
|---|---|---|
| `tokens` | `mint` PK, `coingecko_id` UNIQUE NULL, `symbol`, `name`, `image_url`, `tracking` enum(`core`,`watch`,`none`), `market_cap_rank` NULL, `updated_at` | `pg_trgm` on symbol/name. `tracking` is recomputed by the registry job (core) and the watch-set job (watch, ≤50). |
| `volume_baselines` | PK(`mint`,`source`,`day`), `volume_usd` | `source` ∈ {`coingecko_aggregate`,`onchain_top_pool`}, `pool_address` NULL (set for `onchain_top_pool`). Complete UTC days only. Last 8 kept. |
| `reports` | `id`, `slug` UNIQUE, `subject_mint`, `generated_at`, `data_as_of`, `methodology_version`, `payload` jsonb, `created_by` NULL | Immutable |
| `users`, `wallets`, `watchlist_items` | `wallets.address` PK → `user_id`; watchlist PK(`user_id`,`mint`), max 50 per user | Phase 5 migration (expand-only) |

Redis keys:

- `cg:<endpoint>:<hash>` → `{data, fetched_at}`. Key TTL = max stale age. Freshness is judged from `fetched_at`.
- `tracked:core`, `tracked:watch` → `{built_at, rows: TokenRow[]}`
- `cg:budget:{all|scheduled}:YYYY-MM`
- `siws:nonce:<nonce>` → the stored `SolanaSignInInput` (300 s)
- `session:<sid>` (7 d)

### CoinGecko endpoint map: **measured in Task 0.1 (2 Dec)**, see `docs/coingecko-integration.md` and `backend/tests/fixtures/coingecko/`

| Use | Endpoint | Fresh TTL | Max stale |
|---|---|---|---|
| Registry mint↔id | `/coins/list?include_platform=true` (3.85 MB; mint at `platforms.solana`, about 7k Solana coins). **Special case:** native `solana` has `platforms:{}`, so map id `solana` to the wSOL mint and skip id `wrapped-solana` (same mint). | 24 h | 7 d |
| Core market rows | `/coins/markets?vs_currency=usd&category=solana-ecosystem&per_page=100&price_change_percentage=24h,7d` (returns 100 rows, 99 of them with a Solana mint) | worker 5 min | 30 min |
| Watch market rows (listed) | `/coins/markets?vs_currency=usd&ids=<≤50>` (50 confirmed) | worker 30 min | 90 min |
| On-chain token rows | `/onchain/networks/solana/tokens/multi/{≤50 addrs}?include=top_pools`. **Limit 50 measured** (51 → 400 `maximum 50 addresses allowed`). Unknown addresses are silently omitted. Gives token-level `volume_usd.h24` and `total_reserve_in_usd` (strings), plus **only 1 top pool per token** (in `included[]`). | worker 10 min (core) / 30 min (watch) | 30 / 90 min |
| Baseline, listed | `/coins/{id}/market_chart?vs_currency=usd&days=8&interval=daily` → `total_volumes`. Points fall at UTC midnight, **plus a final live "now" point (rolling 24 h), which must be dropped**. Use the last 7 midnight points. | daily | 48 h |
| Baseline, unlisted | `/onchain/networks/solana/pools/{top_pool}/ohlcv/day?currency=usd` → `ohlcv_list[i][5]`, newest first, **index 0 is the partial current day and must be dropped**. The pool is pinned to the token's top pool from `multi`, so the baseline and the 24 h value come from the **same pool**. | daily | 48 h |
| Coin detail | `/coins/{id}?localization=false&tickers=false&community_data=false&developer_data=false` (about 30 KB instead of 99 KB) | 5 min | 24 h (metadata only, prices not taken from it) |
| History chart | `/coins/{id}/market_chart?vs_currency=usd&days=1\|7\|30\|90\|365` (`vs_currency` is required, else 422). Spacing: 1d is 5 min, 7/30/90d hourly, 365d daily. | 5–30 min | 1d: 30 min; ≥7d: 6 h |
| Trending pools | `/onchain/networks/solana/trending_pools` | 2 min | 15 min |
| Token on demand | `/onchain/networks/solana/tokens/{mint}`, `…/info`, `…/pools` (`…/pools` is the **full pool list** used for `top_pool_share` and `buy_sell_ratio`; buys and sells are from the queried token's perspective) | 60 s / 1 h / 60 s | 15 min / 7 d / 15 min |
| Pool | `/onchain/networks/solana/pools/{addr}`, `…/ohlcv/hour?aggregate=1&limit=100&currency=usd` (newest first) | 60 s / 5 min | 15 min / 1 h |
| Trades (Should) | `/onchain/networks/solana/tokens/{mint}/trades` (about 300 trades, 180–310 KB; normalise to the latest 50) | 30 s | 5 min |
| Search | `/search?query=`, `/onchain/search/pools?query=&network=solana` | 5 min | 1 h |
| Health | `/ping` | — | — |

`tracked:*` rows older than their max stale age make the overview and discovery sections render "Market data temporarily unavailable" (with the last update time) instead of numbers.

**Scheduled budget (hard-capped; recomputed after the Task 0.1 measurements, still 24,690 with multi batches of 50: 100 core mints in 2 calls, ≤50 watch mints in 1, unlisted baselines take 1 pool-OHLCV call each):**

| Job | Calls/month |
|---|---|
| core markets (1 per 5 min) | 8,640 |
| core on-chain (2 per 10 min) | 8,640 |
| watch markets + on-chain (2 per 30 min) | 2,880 |
| baselines (≤150 per day) | 4,500 |
| registry | 30 |
| **Total** | **≈ 24.7k** |

The cap of 30k is enforced by `BudgetGuard` on the `scheduled` counter. Overrunning it skips jobs, logs, and flips `/health/upstream` to `degraded`. It never steals interactive budget.

### Indicators (`backend/app/analytics/metrics.py`; each returns `Metric{value, reason, source}`)

| Function | Definition | Inputs (single source) | Null reason |
|---|---|---|---|
| `volume_vs_median(vol_24h, prior_daily, source)` | `vol_24h / median(last 7 complete UTC days) − 1`. Unusual when `≥ 1.0` and `vol_24h ≥ $100k` | Listed: `/coins/markets.total_volume` vs `market_chart` midnight `total_volumes` (both `coingecko_aggregate`; the spike showed the live point equals `total_volume`). Unlisted: pinned top pool's `volume_usd.h24` vs the same pool's complete day-candle volumes (both `onchain_top_pool`). Token-level on-chain volume is **never** compared with single-pool candles. | `insufficient_history` (<3 days), `zero_baseline`, `baseline_stale`, `top_pool_changed` (the pinned pool is no longer the top pool, so the baseline resets) |
| `dex_volume_to_liquidity(dex_vol_24h, liquidity_usd)` | DEX 24h volume ÷ DEX liquidity, **token-level, both on-chain** (all pools): `multi`/token `volume_usd.h24` ÷ `total_reserve_in_usd`. Never CoinGecko aggregate volume over DEX liquidity. | token attributes (available for tracked rows, so it is sortable in discovery) | `no_liquidity` |
| `top_pool_share(reserves)` | `max / sum` of pool reserves | `…/tokens/{mint}/pools` (token page and report only; `multi` returns just 1 pool) | `no_pools` |
| `buy_sell_ratio(buys, sells)` | 24h buys ÷ sells summed over the token's pools (token perspective) | `…/tokens/{mint}/pools` (token page and report only) | `no_sells` |
| *(all on-chain indicators)* | **Not computed for SOL / wSOL**: its on-chain top pool and reserves are polluted by spam pools (the spike found a $2.3B one-day-old pool). Reason `not_meaningful_for_base_asset`. | — | — |

The UI labels the volume source on indicator 1 ("CoinGecko aggregate volume, all markets" or "On-chain volume, top DEX pool"). On-chain volume is far below the aggregate (JUP $3.5M vs $42.7M), so a value is never compared across sources. `docs/methodology.md` documents that CoinGecko daily volumes are the values CoinGecko reports per UTC day point, which the spike confirms. Gainers/losers use the floor `liquidity_usd ≥ $50k`.

### API contract (`/api/v1`)

Must: `GET /health/live` · `GET /health/ready` · `GET /health/upstream` · `GET /overview` → `{sol, ecosystem, gainers, losers, unusual_volume, trending_pools, as_of, stale}` (each section nullable with reason) · `GET /tokens?sort=market_cap|volume_24h|change_24h|volume_vs_median|dex_vol_liq&order&page&per_page≤100` · `GET /search?q=` (2–64 chars; base58 32–44 → mint, then pool) · `GET /tokens/{mint}` → `TokenDetail{meta, market|null, onchain, indicators, links, as_of, stale}` · `GET /tokens/{mint}/chart?days=` → `Series{prices, volumes, market_caps|null, source}` · `GET /tokens/{mint}/pools` · `GET /pools/{address}` · `GET /pools/{address}/ohlcv` · `POST /reports/token/{mint}` → `{slug}` · `GET /reports/{slug}` · `GET /reports?page=`.
Should: `GET /tokens/{mint}/trades` · `POST /auth/nonce` · `POST /auth/verify` · `POST /auth/logout` · `GET /me` · `GET|PUT|DELETE /watchlist[/{mint}]`.

**Canonical rate limits.** Defined once in `backend/app/api/limits.py`. Tasks reference these names and never restate the numbers.

| Name | Limit | Key |
|---|---|---|
| `READ` | 120 / min | client IP (`CF-Connecting-IP` via trusted proxy) |
| `AUTH` | 10 / min | client IP |
| `REPORT_CREATE` | 5 / hour | user id if signed in, else client IP |

Mutations need an `Origin` equal to `PUBLIC_BASE_URL`.

**Health semantics:**

| Route | Checks | Used by | Upstream outage |
|---|---|---|---|
| `/health/live` | process only | Docker healthcheck | unaffected |
| `/health/ready` | Postgres + Redis | deploy gate and rollback trigger | unaffected |
| `/health/upstream` | CoinGecko `/ping`, budget counters, `tracked:*` age → `ok\|degraded\|down` | separate UptimeRobot monitor only | flips here, **never** fails deploys or container health |

### Frontend routes

Must: `/` · `/discover` · `/token/[mint]` · `/pool/[address]` · `/reports/[slug]` · `/reports` · `/methodology`. Should: `/watchlist`. Global header has search and the wallet button (Phase 5). Footer has attribution and the disclaimer.

---

## Schedule (solo, 13 days)

| Dates | Phase | Exit criterion |
|---|---|---|
| Wed 2 Dec | **0a** Endpoint spike: **hard gate** | Endpoint map corrected, fixtures recorded, budget recomputed |
| Thu 3 Dec | **0b** Minimal deployable skeleton | `https://<domain>/` (Next) and `/api/v1/health/ready` via CI deploy |
| Thu 3 – Sat 5 | **1** Data layer & read API | Must-tier read endpoints green on fixtures, live on prod |
| Sat 5 – Mon 7 | **2** Frontend spine pages | Spine steps 1–4 in prod |
| Tue 8 – Wed 9 | **3** Indicators + baselines + backup | Spine step 5. Nightly verified backups running |
| Wed 9 – Wed 10 | **4** Research report + share | **Demo-ready** (spine 1–7 in prod) |
| Thu 11 | **5** Wallet SIWS + watchlist (+ trades if time) | §13 criteria 5–6 met |
| Fri 12 | **6** Essential hardening. **Freeze at end of day** | Review Focus green, CSP decision made, rollback drill done |
| Sat 13 – Mon 14 | **7** Docs, screenshots, video, `v1.0.0` | Submission checklist complete |
| Tue 15 | Buffer / submit | Submitted |

**If behind:** drop trades → pool page shrinks to stats only → `/reports` index folds into the token page → watchlist UI shrinks to a star toggle plus a list. The wallet day is kept. **If ahead:** daily report → compare → categories → OG image.

---

## Phase 0a — CoinGecko endpoint spike: HARD GATE (2 Dec)

### Task 0.1: Validate endpoints with the real key, record fixtures, correct the map
**Files:** `backend/scripts/capture_fixtures.py` (standalone `uv run` script, no app code needed), `backend/tests/fixtures/coingecko/*.json`, `docs/coingecko-integration.md`.
- [x] For SOL, JUP, BONK, one on-chain-only mint and one pool, call every endpoint-map row. Record for each: exact path and params that work, HTTP status, response shape (key paths actually used), null/string numeric behaviour, and plan gating.
- [x] Confirm specifically:
  1. `include_platform=true` exposes Solana mints.
  2. `solana-ecosystem` is the right category id and `per_page=100` returns 100.
  3. **`tokens/multi` max addresses**: try 30, 50 and 51 and record the error at the limit.
  4. `include=top_pools` returns `reserve_in_usd`, `volume_usd.h24` and `transactions.h24.{buys,sells}` per pool.
  5. On-chain token `volume_usd.h24` exists.
  6. `market_chart?days=8&interval=daily` point timestamps (UTC midnight?) and whether the last point is a partial day.
  7. On-chain token OHLCV `day` availability on Analyst and candle volume field.
  8. Pool OHLCV `hour` params.
  9. Token-trades availability.
  10. `/coins/markets?ids=` with 50 ids.
  11. **Rate-limit behaviour**: response headers on normal calls, and the status, body and `Retry-After` when bursting about 520 calls in 60 s against `/ping`.
- [x] Save fixtures trimmed to ≤5 records each (test-only). Write the findings into `docs/coingecko-integration.md`. **Update this plan's endpoint map, batch sizes and budget table** with the measured values before Task 1.2. If a must-tier endpoint is gated or missing, choose the replacement now.
- [x] Commit `chore: coingecko endpoint spike, fixtures and corrected endpoint map`.

## Phase 0b — Minimal deployable skeleton (3 Dec)

Goal: frontend and API live behind Caddy with CI/CD. **Nothing else.** Infra polish is deferred to the task that needs it.

### Task 0.2: Scaffold + Settings + liveness/readiness
**Files:** root (`.gitignore`, `.env.example`, `.gitleaks.toml`, stub `README.md`), `backend/{pyproject.toml,app/main.py,app/config.py,app/db.py,app/redis.py,app/api/v1/health.py}`, `frontend/` (create-next-app TS, Tailwind, App Router, `src/`, `output: "standalone"`), `docs/architecture.md`, `docs/superpowers/plans/2026-12-02-solana-intelligence-desk.md` (this plan).
**Interfaces:** `Settings` (`COINGECKO_API_KEY: SecretStr`, `CG_BASE_URL`, `CG_RATE_LIMIT_PER_MIN=400`, `CG_MONTHLY_BUDGET=500000`, `CG_SCHEDULED_MONTHLY_CAP=30000`, `CORE_SET_SIZE=100`, `WATCH_REFRESH_CAP=50`, `DATABASE_URL`, `REDIS_URL`, `PUBLIC_BASE_URL`, `PUBLIC_DOMAIN`, `SIWS_CHAIN_ID`, `SESSION_TTL_SECONDS=604800`, `ENV`). `create_app()`, `get_session()`, `get_redis()`.
- [x] Tests: `test_api_key_is_secret`, `test_live_ok_without_dependencies`, `test_ready_reports_db_and_redis`, `test_ready_503_when_redis_down`.

### Task 0.3: Compose + Caddy + Alembic baseline
**Files:** `backend/Dockerfile`, `frontend/Dockerfile` (both non-root), `infra/docker-compose.yml` (web, api, postgres, redis, migrate; no caddy service), `infra/docker-compose.dev.yml` (adds a local caddy), `infra/Caddyfile.dev`, `infra/caddy/sid.caddy` (host Caddy snippet), `backend/alembic.ini`, `migrations/` with the `tokens` table only. Later tables are added by the tasks that need them, expand-only.
- [x] Caddy: `handle /api/* → api`, `handle → web`. Prod routing is the host Caddy snippet `infra/caddy/sid.caddy` (127.0.0.1:8310 / 3310, automatic HTTPS, HSTS without includeSubDomains, nosniff; applied manually, see runbook). `Caddyfile.dev` serves the local single origin. **No CSP yet.**
- [x] `docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml up --build` locally → page and `/api/v1/health/ready` ok. Test `test_upgrade_downgrade_roundtrip`.

### Task 0.4: Local checks + manual deploy + non-invasive VPS setup
**Files:** `scripts/check.sh`, `infra/deferred/github-actions/{ci,deploy}.yml` (parked), `infra/scripts/{setup-vps,deploy}.sh`, `docs/runbook.md`.
- [x] `scripts/check.sh` (replaces CI; `--fast`, `--no-docker`): backend (ruff, mypy, pytest with local Postgres/Redis if up), frontend (eslint, `tsc`, vitest, `next build`), gitleaks, openapi-drift, and **migration lint** (fails on `op.drop_*`, `op.alter_column(... nullable=False)` or renames in `migrations/versions/`). Checks never call CoinGecko.
- [ ] *(script written; run pending VPS details)* `setup-vps.sh` (non-invasive, no root except `/opt/sid`): checks docker/compose, creates `/opt/sid/{backups,app,.env(600)}`, clones the repo, checks ports 3310/8310. No UFW, sshd, Docker install, user or host-Caddy changes. DNS A record and the host Caddy block are manual (runbook).
- [x] `deploy.sh [git-ref]` (`set -euo pipefail`; run from `/opt/sid/app`; guards: project `sid`, `.env` mode 600, ports not 8080/3000): *(written + shellchecked; first real run pending VPS details)*
  1. `git fetch` + `checkout --detach <ref>`; `SHA=$(git rev-parse HEAD)`; `prev` from `.last_good_sha`.
  2. `IMAGE_TAG=<sha> docker compose build api web` (about 1.5 GB RAM; warns below 1200 MB available).
  3. `run --rm migrate`.
  4. `up -d --remove-orphans` combined with the readiness poll in one `if` (loopback `/api/v1/health/ready` and web `/`, up to 60 s).
  5. On failure: `IMAGE_TAG=<prev> docker compose up -d` (no down-migration, because schema changes are expand-only) and exit 1.
  6. On success: write `.last_good_sha` and remove `sid-api`/`sid-web` tags beyond the newest 3 by explicit `docker rmi repo:tag` (no prune). Warn-only check of the public URL.
- [ ] Verify: manual deploy + host Caddy block → public HTTPS skeleton. Commit.

## Phase 1 — Data layer & read API (3–5 Dec)

### Task 1.1: Rate limiter + budget guards
**Files:** `backend/app/coingecko/ratelimit.py`.
**Interfaces:** `RateLimiter.acquire()` (Redis 60 s sliding window; waits up to 10 s, else raises `UpstreamBudgetExceeded`). `BudgetGuard.reserve(priority) -> bool` (atomic check-and-count; `allow` is a read-only pre-flight): counters `all`, `scheduled`, `interactive` plus an hourly interactive counter. Scheduled is refused only at `CG_SCHEDULED_MONTHLY_CAP`. Interactive is refused at `98% of CG_MONTHLY_BUDGET - CG_SCHEDULED_MONTHLY_CAP` or at `CG_INTERACTIVE_HOURLY_CAP` per hour.
- [ ] Tests: `test_allows_up_to_limit_then_waits`, `test_scheduled_blocked_at_scheduled_cap`, `test_scheduled_blocked_at_80pct_total`, `test_interactive_allowed_until_98pct`, `test_budget_keys_roll_monthly`.

### Task 1.2: CoinGecko client with per-endpoint stale policy
**Files:** `backend/app/coingecko/{client,cache,policies,raw}.py`.
**Interfaces:**
- `policies.py`: `CachePolicy{fresh_ttl: int, max_stale: int}` and `POLICIES: dict[str, CachePolicy]` mirroring the endpoint-map columns. This is the single source of truth.
- `cached_fetch(name, params, fetcher, priority) -> Cached[T]{data, as_of, stale}`:
  - fresh hit → return
  - otherwise fetch under a `SET NX` stampede lock
  - on upstream failure, return the cached value only if `now − fetched_at ≤ max_stale` (with `stale=True`)
  - otherwise raise `UpstreamUnavailable`
- `CoinGeckoClient`: one method per endpoint-map row, each taking `priority`. Retries: 3, backoff honouring `Retry-After`. Timeout 10 s.
- `UpstreamUnavailable` maps to a 503 `{"error":"upstream_unavailable"}` at route level only when the whole response depends on it. Sections degrade to `null` + `data_unavailable` instead.
- [ ] Tests:
  - `test_sends_pro_key_header`
  - `test_cache_hit_skips_upstream`
  - `test_retries_on_429_honouring_ratelimit_reset` (measured: 429 body is plain-text `Throttled`, no `Retry-After`, fixed per-minute window, `x-ratelimit-reset` = next minute; normal 200s carry no rate-limit headers)
  - `test_serves_stale_within_max_age`
  - `test_stale_beyond_max_age_not_served`
  - `test_policies_cover_every_client_method`
  - `test_key_never_in_error_response`

### Task 1.3: Normalisation, registry, capped tracked sets, worker
**Files:** `backend/app/domain/schemas.py`, `services/{registry,tracked}.py`, `worker/{settings,jobs}.py`, compose `worker` service.
**Interfaces:**
- `to_float(v) -> float|None`. Models `MarketQuote, TokenRow, TokenDetail, PoolRow, Series, Metric, Page[T]`.
- Jobs:
  - `refresh_token_registry` (daily 00:00 UTC, and on startup if empty; sets `tracking='core'` for exactly `CORE_SET_SIZE` mints, SOL forced)
  - `refresh_watch_set` (every 30 min; selects ≤ `WATCH_REFRESH_CAP` watchlisted non-core mints → `tracking='watch'`, the rest `none`)
  - `refresh_core_rows` (5 min markets / 10 min on-chain → `tracked:core`)
  - `refresh_watch_rows` (30 min → `tracked:watch`)
  - all use `priority="scheduled"`
- `resolve_mint(mint) -> Token|None`.
- [ ] Tests:
  - `test_normalise_handles_null_and_string_numbers`
  - `test_core_set_is_at_most_100_with_sol`
  - `test_sol_replaces_rank_100_when_absent`
  - `test_watch_set_capped_at_50`
  - `test_scheduled_universe_never_exceeds_150`
  - `test_onchain_batches_respect_measured_limit`
  - `test_jobs_skip_when_scheduled_budget_exhausted`
  - `test_resolve_unknown_mint_creates_untracked_row`
  - `test_registry_maps_solana_to_wsol_and_skips_wrapped_solana`
  - `test_multi_missing_addresses_yield_null_onchain`

### Task 1.4: Overview, discovery, token and pool endpoints
**Files:** `services/{overview,discovery,tokens,pools}.py`, `api/limits.py`, `api/v1/{overview,tokens,pools}.py`.
- [ ] Overview and discovery read `tracked:core` (no per-request upstream calls), and the gainers/losers floor applies. Indicators stay `{}` until Phase 3. Chart source: `market_chart` if listed, otherwise on-chain token OHLCV. `limits.py` defines `READ`, `AUTH` and `REPORT_CREATE` as in the contract, with `READ` applied to all read routes.
- [ ] Tests:
  - `test_overview_shape`
  - `test_overview_sections_unavailable_when_rows_too_old`
  - `test_gainers_exclude_low_liquidity`
  - `test_tokens_sort_by_volume_desc`
  - `test_pagination_bounds`
  - `test_token_detail_listed`
  - `test_token_detail_onchain_only`
  - `test_token_detail_invalid_mint_422`
  - `test_chart_source_switches_to_onchain`
  - `test_pool_detail`
  - `test_read_rate_limit_429`

### Task 1.5: Search
**Files:** `services/search.py`, `api/v1/search.py`.
- [ ] Validate length 2–64 and charset. Base58 32–44 → mint, then pool. Text → local `pg_trgm` first, then `/search` filtered to Solana mints.
- [ ] Tests: `test_search_by_symbol_local_first`, `test_search_by_mint_resolves`, `test_invalid_address_no_upstream_call`, `test_emoji_and_long_query_422`. Deploy and check live SOL, JUP and an unlisted mint.

## Phase 2 — Frontend spine pages (5–7 Dec)

> Before UI work, invoke `frontend-design` (dense, dark-first "research desk", tabular numerals) and `dataviz` (chart palette and marks).

### Task 2.1: Shell, API client, formatting, attribution
**Files:** `src/lib/api/{schema.d.ts,server.ts,client.ts}`, `src/lib/format.ts`, `src/components/layout/{Header,Footer,SearchBox}.tsx`, `src/components/attribution/CoinGeckoAttribution.tsx`, `src/components/data/{AsOfBadge,MetricValue,ChangePill,DataTable,Unavailable}.tsx`, `src/app/{layout.tsx,methodology/page.tsx}`, `public/brand/`.
**Interfaces:** `apiServer<T>(path, {revalidate=30})` (SSR fetches must forward the incoming request's client IP as `X-Forwarded-For`: the web container is a trusted peer, so otherwise all SSR traffic shares one READ rate-limit bucket), `apiClient`, `formatUsd|formatPct|formatCompact(n|null)`, `<CoinGeckoAttribution variant onchain?>`, `<AsOfBadge asOf stale>`, `<Unavailable reason lastUpdated?>`.
- [ ] Vitest: `format.test.ts` (null, `NaN` and `Infinity` → `—`; `1234567 → $1.23M`), `AsOfBadge.test.tsx`, `Unavailable.test.tsx`, `Attribution.test.tsx`.

### Task 2.2: Overview `/` + discovery `/discover`
**Files:** `src/app/page.tsx`, `src/components/overview/{SolHero,EcosystemStats,MoversList,TrendingPools,UnusualVolume}.tsx`, `src/app/discover/page.tsx`.
- [ ] Per-section Suspense, error boundaries and `Unavailable` states. Discovery state lives in the URL.
- [ ] Vitest: `MoversList` links and empty state.

### Task 2.3: Token page + simple pool page
**Files:** `src/app/token/[mint]/page.tsx`, `src/components/token/{TokenHeader,PriceChart,RangeTabs,LiquiditySummary,PoolsTable,IndicatorsPanel,ExternalLinks}.tsx`, `src/components/charts/{LineChart,VolumeBars}.tsx`, `src/app/pool/[address]/page.tsx`.
- [ ] Token page: stats, price and volume chart with range tabs, liquidity, pools table, links, `generateMetadata`, on-chain-only notice. Pool page: stats, reserves, buys/sells, hourly price line.
- [ ] Playwright against the dev stack + `stub_server.py` (fixtures): `token page shows price, chart, pools, attribution`, `onchain-only token renders with notice`, `search by mint navigates to token`, `pool page renders`, `stale upstream shows as-of badge`. Deploy.

## Phase 3 — Indicators, baselines, backup (8–9 Dec)

### Task 3.1: Metric functions
**Files:** `backend/app/analytics/metrics.py`.
- [ ] Tests (exact values):
  - `volume_vs_median(300, [100]*7, "coingecko_aggregate").value == 2.0`
  - `volume_vs_median(300, [100,100], …).reason == "insufficient_history"`
  - `test_metrics_zero_liquidity_returns_none`
  - `top_pool_share([50,30,20]).value == 0.5`
  - `buy_sell_ratio(10, 0).reason == "no_sells"`
  - `is_unusual(1.5, 50_000) is False`
  - `test_metric_carries_source`

### Task 3.2: Baselines + wiring + methodology
**Files:** `models/volume_baseline.py` (+ migration), `worker/jobs.py` (`refresh_volume_baselines`, daily 00:30 UTC and on startup if empty), `services/{tokens,discovery,overview}.py`, `src/components/token/IndicatorsPanel.tsx`, `src/components/overview/UnusualVolume.tsx`, `docs/methodology.md`.
- [ ] Baselines for core + watch, **complete UTC days only**. Listed → `coingecko_aggregate` (drop the live non-midnight point). Unlisted → `onchain_top_pool` (pool pinned from `multi`; drop candle index 0). Untracked tokens compute on demand (cached 6 h, same source rule). A baseline older than 48 h gives reason `baseline_stale`.
- [ ] `indicators = {volume_vs_median, dex_volume_to_liquidity, top_pool_share, buy_sell_ratio}`. Discovery gains the `volume_vs_median` and `dex_vol_liq` sorts. Overview `unusual_volume` = top 10 flagged.
- [ ] UI: value, Analysis chip, source label, definition tooltip → `/methodology#<id>`, plain-language null reason.
- [ ] Tests:
  - `test_baseline_upsert_idempotent`
  - `test_baseline_excludes_partial_today`
  - `test_listed_and_unlisted_sources_never_mixed`
  - `test_market_chart_live_point_dropped`
  - `test_unlisted_baseline_resets_when_top_pool_changes`
  - `test_sol_onchain_indicators_not_meaningful`
  - `test_token_indicators_present_with_reasons`
  - `test_overview_unusual_volume_flagged_only`
  - `test_discovery_sort_by_volume_vs_median`

### Task 3.3: Backups before production data matters
**Files:** `infra/scripts/backup.sh`, crontab entry in `docs/runbook.md`.
- [ ] `set -euo pipefail`. `docker compose exec -T postgres pg_dump -Fc` writes to a temp file (custom format, so no shell pipe). Fail if the size is 0 or `pg_restore --list` fails. `mv` atomically to `backups/sid-YYYYMMDD.dump` and keep 7. A non-zero exit pings a failure URL (`BACKUP_FAIL_PING_URL`, optional).
- [ ] Verify once: restore into a scratch `postgres` container and count rows in `tokens`. Deploy.

## Phase 4 — Research report + share (9–10 Dec) → Demo-ready

### Task 4.1: Single data bundle + builder + narrative
**Files:** `services/bundle.py`, `reports/{builder,narrative}.py`.
**Interfaces:**
- `async def collect_token_bundle(mint) -> TokenBundle{detail: TokenDetail, chart_30d: Series, pools: list[PoolRow], indicators: dict[str, Metric], components_as_of: dict[str, datetime], sources: dict[str, str]}`. It gathers **once**, concurrently, through the same services (and cache) as the token page.
- `build_token_report(bundle) -> ReportPayload` is a **pure function, with no I/O**. `ReportPayload{title, subject, data_as_of = min(components_as_of), components_as_of, methodology_version, sources, sections: [{heading, statements: [Statement{kind: "fact"|"analysis", text, refs}], table?}]}`.
- Sections: Market snapshot · Price performance (24h/7d/30d) · Liquidity & pools · Activity (indicators, with source labels) · Data notes (unavailable components and null reasons).
- [ ] Tests:
  - `test_builder_is_pure` (same bundle → identical payload; no network calls under respx)
  - `test_every_fact_refs_resolve_to_payload_values`
  - `test_no_analysis_without_supporting_fact`
  - `test_data_as_of_is_oldest_component`
  - `test_report_handles_missing_market_data`
  - `test_report_onchain_only_token`

### Task 4.2: Persistence, endpoints, pages
**Files:** `models/report.py` (+ migration), `api/v1/reports.py`, `src/app/reports/{page.tsx,[slug]/page.tsx}`, `src/components/reports/{Statement,ReportSection,ShareBar}.tsx`, the token-page "Generate research report" button.
- [ ] `POST /reports/token/{mint}` (limit `REPORT_CREATE`) → collect bundle → build → insert the immutable row (slug `{symbol}-{yyyymmdd}-{6char}`). `GET /reports/{slug}` returns the stored payload verbatim and **never re-fetches**. There is no update or delete route.
- [ ] Share page: public. Facts and analysis are visually distinct. Shows "Data as of" with per-component times, methodology version link, attribution, copy-link and X intent, static `og:*` meta, print stylesheet.
- [ ] Tests: `test_get_report_returns_stored_payload_without_upstream_calls`, `test_token_report_slug_unique`, `test_report_create_rate_limited`, `test_get_report_404`. Playwright: `generate report → open slug in fresh context (no auth) → statements + attribution visible`.
- [ ] Deploy. **Demo-ready check:** walk spine steps 1–7 on production and fix everything before starting Phase 5.

## Phase 5 — Wallet SIWS + watchlist (11 Dec, isolated)

### Task 5.1: Backend SIWS verification (standard format, reference-conformant)
**Files:** `frontend/scripts/gen-siws-vectors.ts`, `backend/tests/fixtures/siws_vectors.json`, `backend/app/auth/{siws,policy,sessions,deps}.py`, `api/v1/auth.py`, migration (`users`, `wallets`, `watchlist_items`).

**Accepted formats (explicit):** plain SIWS UTF-8 text only, as produced by `createSignInMessageText`. This works with Wallet Standard `solana:signIn` 1.0.0 and 1.1.0 (the server **never sets `useOffchainMessage`**) and with the `signMessage` fallback. These are rejected with code `unsupported_message_format`:
- outputs with `signedMessageFormat.kind == "offchainMessage"`
- any `signedMessage` beginning with the off-chain signing-domain prefix `\xffsolana offchain`
- any `signedMessage` that does not parse as SIWS text

Off-chain support is a stretch item. It needs the header layout from the Solana off-chain message signing spec plus its own vectors.

**chainId:** `SIWS_CHAIN_ID` must be in the SIWS grammar's allowed set `{"mainnet","testnet","devnet","localnet","solana:mainnet","solana:testnet","solana:devnet"}` (the TS type is plain `string`, so the grammar is the authority). The default is `"mainnet"`. The Task 5.2 manual check confirms Phantom, Solflare and Backpack accept it. If any wallet rejects it, switch to `"solana:mainnet"` and record the result in `docs/solana-integration.md`.

**Interfaces:**
- `POST /auth/nonce {address}` (limit `AUTH`) creates input `{domain: PUBLIC_DOMAIN, address, statement, uri: PUBLIC_BASE_URL, version: "1", chainId: SIWS_CHAIN_ID, nonce: 16 alnum, issuedAt: now, expirationTime: now+5m}`, stores it at `siws:nonce:<nonce>` (TTL 300 s), and returns it.
- `POST /auth/verify {nonce, output: {account: {address, publicKey: b64}, signedMessage: b64, signature: b64, signedMessageFormat?}}`.
- `siws.py`: `create_sign_in_message_text(fields) -> str`, `parse_sign_in_message(data: bytes) -> SignInFields|None` (anchored grammar, UTF-8 strict), `verify_sign_in(input, output) -> VerifyResult`. This is a port of reference `verifySignIn`:
  - the 32-byte public key base58-encodes to `account.address`
  - `signedMessage` parses
  - every input field equals the parsed field (absent ↔ absent)
  - `account.address == parsed.address`
  - the rebuilt canonical text is byte-equal to `signedMessage`
  - ed25519 verify with PyNaCl (libsodium, strict)
- `policy.py`: `check_policy(stored_input, parsed, now) -> PolicyResult`:
  - domain == `PUBLIC_DOMAIN`, uri == `PUBLIC_BASE_URL`, chainId == `SIWS_CHAIN_ID`, version == `"1"`
  - `issuedAt` equals stored and is not in the future (±30 s skew)
  - `now < expirationTime`
  - no `notBefore`, `requestId` or `resources` unless issued
  - nonce matches the stored key
- **Nonce lifecycle:** read the stored input with `GET` (missing → `nonce_unknown_or_expired`), run verification and policy, and **only on success** consume atomically via `GETDEL`. If `GETDEL` returns nil (a concurrent request won), reject `nonce_used`. Failed attempts don't consume the nonce, but they are bounded by `AUTH` and the 300 s TTL.
- On success: upsert user and wallet, create the session, set the `sid` cookie (HttpOnly, Secure, SameSite=Lax, 7 d). `logout`, `/me`, `current_user`, `optional_user`, `require_same_origin`.

- [ ] **Reference conformance:** `gen-siws-vectors.ts` (run with `npm run siws:vectors`, output committed; a CI job reruns it and diffs) uses test keypairs and the reference `createSignInMessageText` + `verifySignIn` to emit ~15 vectors `{input, output, expected: bool}`:
  - valid minimal and full-field
  - tampered statement, nonce, domain and chainId
  - publicKey/address mismatch
  - signature from another key
  - reordered lines
  - trailing newline
  - non-UTF-8 bytes
  - extra unexpected field
  - off-chain-prefixed bytes with a valid signature over them
- [ ] Python tests:
  - `test_matches_reference_on_all_vectors` (`verify_sign_in(...).ok == expected` for every vector)
  - `test_message_text_byte_identical_to_reference`
  - `test_offchain_envelope_rejected_with_code`
  - `test_offchain_format_flag_rejected_with_code`
  - `test_wrong_domain_rejected`
  - `test_wrong_uri_rejected`
  - `test_wrong_chain_rejected`
  - `test_expired_rejected`
  - `test_nonce_unknown_rejected`
  - `test_failed_verification_does_not_consume_nonce`
  - `test_replayed_nonce_rejected`
  - `test_concurrent_verify_only_one_succeeds` (two tasks share one valid output; exactly one 200)
  - `test_verify_success_sets_secure_cookie`
  - `test_logout_revokes_session`
  - `test_cross_origin_post_403`
  - `test_chain_id_setting_must_be_in_grammar_set`

### Task 5.2: Frontend wallet + watchlist
**Files:** `src/components/wallet/{WalletProviders,ConnectButton,useSignIn,WatchButton}.tsx`, `src/app/watchlist/page.tsx`, `backend/app/{services,api/v1}/watchlist.py`.
- [ ] Wallet adapter with Wallet Standard autodetect. `useSignIn`:
  1. connect
  2. `POST /auth/nonce {address}`
  3. if the wallet has `solana:signIn`, call `signIn(input)` **without** `useOffchainMessage`
  4. otherwise call `signMessage(utf8(createSignInMessageText(input)))` and assemble the same output shape
  5. `POST /auth/verify`
  6. on `unsupported_message_format` from `signIn`, retry once via the `signMessage` path

  No RPC calls and no transactions.
- [ ] Watchlist: `PUT/DELETE /watchlist/{mint}` (auth + same-origin, idempotent, max 50 per user), `GET /watchlist` (rows from `tracked:*` or on-demand cache). Watch-set membership follows the capped `refresh_watch_set` policy. Reports created while signed in are listed as "My research".
- [ ] Tests:
  - backend: `test_watchlist_requires_auth_401`, `test_add_is_idempotent`, `test_max_50_items_per_user`, `test_watchlist_returns_rows_for_uncapped_mints_on_demand`
  - Vitest: `signs in via signIn feature without offchain option`, `falls back to signMessage`, `retries via signMessage on unsupported_message_format`, `user rejection shows retry message`
  - Playwright with an injected Wallet Standard test wallet: `sign in, star token, see it on /watchlist`
- [ ] Manual on production: Phantom, Solflare and Backpack sign in, and the accepted `chainId` is recorded. If time remains, add the trades widget. Deploy.

## Phase 6 — Essential hardening (12 Dec, freeze at end of day)

- [ ] **UI redesign pass** (owner request, 2 Dec): the owner dislikes the current "research desk" look. Ask what to change (colours, density, typography or layout), show 2–3 directions via `frontend-design`, then restyle through the `globals.css` tokens and the shared primitives. Schedule it after Demo-ready (10 Dec) and before the freeze.

- [ ] All Review Focus tests pass. Coverage is checked on critical modules only (`coingecko/`, `analytics/`, `auth/`, `reports/`).
- [ ] Run the `security-review` skill and fix the findings. Run `gitleaks detect --log-opts="--all"`. Confirm cookies are Secure, the key is absent from `.next/` (grep), and the rate limits are active.
- [ ] **CSP, tested rather than pasted:**
  1. Deploy `Content-Security-Policy-Report-Only` (self, Next.js nonce via middleware, `connect-src 'self'`, `img-src` CoinGecko and token image hosts, `frame-ancestors 'none'`).
  2. Walk the spine plus wallet sign-in in Phantom, Solflare and Backpack, and collect console violations.
  3. Adjust the policy.
  4. Switch to enforcing **only if** the full walk is clean. Otherwise ship Report-Only and record it in the runbook.
- [ ] Critical accessibility: keyboard navigation through the spine, visible focus, contrast, `aria-sort`.
- [ ] Failure drill: set a bad `CG_BASE_URL` on staging. Within max stale, badges show. Past it, "temporarily unavailable" appears and no 500 pages. `/health/ready` stays ok and `/health/upstream` reports `down`.
- [ ] **Rollback drill:** on the VPS, deploy the current sha with `deploy.sh`, then run `deploy.sh <previous sha>` manually, `/health/ready` is ok and pages render on the newer schema. Then redeploy current.
- [ ] Ops polish: no host-level changes (shared VPS; fail2ban and unattended-upgrades are left to the host owner). UptimeRobot (external, no VPS changes) on `/health/ready` (alerting) and `/health/upstream` (keyword monitor, informational). Playwright `attribution.spec.ts` on all must-tier routes.

## Phase 7 — Submission (13–14 Dec)

> These documents are written for hackathon judges and outside developers.

- [ ] `README.md`:
  - pitch and live URL
  - 2–4 screenshots
  - features by tier, as shipped
  - architecture diagram
  - local setup (`cp .env.example .env` → compose up)
  - env table, tests, deployment
  - "Built during the hackathon 1–15 Dec 2026" with a commit range
  - fixtures note
- [ ] `docs/coingecko-integration.md` (endpoint map with measured limits, why each endpoint is used, caching and max-stale policy, budget table, attribution), `docs/solana-integration.md` (on-chain data, mint identity, SIWS verification design, accepted formats, chainId decision, reference conformance), `docs/methodology.md` (v1.0, volume sources).
- [ ] Video (≤3 min) following the demo spine, plus wallet and watchlist, plus 10 s of architecture. Recorded on production and made public.
- [ ] Tag `v1.0.0`, confirm the deploy, then check off the §12 deliverables and the §13 criteria one by one.

---

## Testing strategy

| Layer | Tool | Scope |
|---|---|---|
| Backend unit | pytest, fakeredis | limiter, budget, cache policy, normalisation, metrics, narrative, SIWS |
| Backend integration | pytest + CI Postgres/Redis + respx fixtures | routes, migrations, jobs, nonce concurrency |
| Reference conformance | reference-generated `siws_vectors.json` | Python SIWS ≡ `@solana/wallet-standard-util` |
| Frontend unit | Vitest + RTL | formatters, badges, attribution, wallet hook |
| E2E | Playwright vs compose + `stub_server.py` | demo spine, stale behaviour, wallet flow |
| Contract | OpenAPI drift; migration lint (both in `scripts/check.sh`) | FE/BE agreement; rollback safety |
| Prod | `deploy.sh` readiness gate, rollback drill, manual wallet checks | each deploy / Phase 6 |

## Risks & mitigations

| Risk | Mitigation |
|---|---|
| Endpoint shapes, limits or gating differ | Task 0.1 hard gate. Policies and endpoints live in one module. |
| Budget drift from watchlists | Core fixed at 100, watch set capped at 50, universe capped at 150. Separate enforced scheduled cap. |
| Old data shown as current | Per-endpoint max stale, `data_unavailable` beyond it, as-of badges |
| SIWS correctness | Reference-conformance vectors, server-held input, explicit format allow-list, atomic success-only nonce consumption |
| Phase 0 overrun | Phase 0b limited to frontend + API behind Caddy with CI/CD. Polish deferred to Phases 3 and 6. |
| Rollback breaks schema | Expand-only migrations enforced by CI lint, plus the rollback drill |
| Demo slip | Demo-ready on 10 Dec, explicit cut order, freeze on 12 Dec |

## Verification (end-to-end)

1. Locally: `docker compose -f infra/docker-compose.yml -f infra/docker-compose.dev.yml up --build`, then `npm run e2e` (stub CoinGecko). Spine, stale and wallet specs pass.
2. `scripts/check.sh` green: backend, frontend, gitleaks, openapi-drift, migration lint, siws-vectors diff.
3. Production:
   - Overview shows live SOL data and the unusual-volume list.
   - Searching "JUP" and pasting a mint both open token pages.
   - Chart, pools and 4 indicators (with source labels) render.
   - Generate a report and open it in incognito. The stored payload is shown, facts and analysis are distinct, and attribution is present.
   - Sign in with Phantom, star a token, and it shows on `/watchlist`.
4. `curl` with a bad mint, an emoji search and `per_page=10000` → 422, and the Redis budget counters are unchanged.
5. Over 24 h after deploy, the `cg:budget:scheduled` counter stays at or under ≈ 830/day, which matches the ≈ 24.7k/month budget table.
6. Repo public, README and docs complete, `.env.example` present, screenshots committed, video public.

## Post-hackathon backlog

Off-chain-message SIWS support · daily ecosystem report · compare · categories · OG images · snapshot history (liquidity change, volatility) · trades streaming · wallet balances/PnL (§6.1) · AI Q&A over stored report payloads with citations (§10) · multi-chain via a `network` parameter.
