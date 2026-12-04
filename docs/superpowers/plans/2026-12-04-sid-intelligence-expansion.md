# SID Intelligence Expansion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Take SID from "what the numbers mean" to "who is behind the activity, how deep the market is, and what evidence supports each sentence". Add SIWS sign-in and a watchlist, wallet intelligence, liquidity depth and evidence-backed reports, all inside the CoinGecko Long Tail **Analytics** track rules.

**Architecture:** Extend the existing FastAPI, Postgres, Redis and Next.js stack. Do not rewrite. All wallet data comes from CoinGecko Analyst on-chain endpoints through the existing `CoinGeckoClient` / `cached_fetch` / `BudgetGuard` path. Jupiter supplies quote-only execution estimates through a small client of its own. No Solana RPC: transactions and accounts link to Solscan. Every finding is deterministic and is written once to an append-only `observations` table. Reports embed their evidence in the immutable JSONB payload (schema v3).

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy async, Alembic (expand-only), arq, Redis, respx, fakeredis. Next.js 16.5 App Router, TanStack Query, Vitest, Playwright. PyNaCl for SIWS.

**Spec:** `chat.txt` (repo root, the design conversation). The user's decisions on 4 Dec 2026 are recorded below under "Decisions". The master plan `docs/superpowers/plans/2026-12-02-solana-intelligence-desk.md` (rev 3) stays authoritative for Phase 5 (SIWS), Phase 6 (hardening) and Phase 7 (submission). This plan references its tasks and does not repeat them.

**First execution step:** copy this file to `docs/superpowers/plans/2026-12-04-sid-intelligence-expansion.md`, commit it on a new branch `feat/intel-expansion` (never on `main`), and add an agent-log entry.

---

## Context

The production SID (phases 0–4, deployed, demo walk passed on 3 Dec) answers *what* the market is doing. The `chat.txt` review proposes turning it into an evidence-backed intelligence product: the wallets behind the activity, what an exit would cost, and the provenance of every claim.

On 4 Dec three findings reshaped that proposal into this plan.

1. **CoinGecko already sells the wallet data on our Analyst plan.** These endpoints are all Analyst+:
   - `tokens/{mint}/trades` (300 trades, 24 h, `tx_from_address`)
   - `tokens/{mint}/top_traders` (beta, ≤50, realized and unrealized PnL, buy/sell counts and USD, `label`, `explorer_url`)
   - `tokens/{mint}/top_holders` (beta, ≤40 on Solana, `percentage` of supply)
   - `wallets/{addr}/trades` (7 d by default, 30 d max, includes `pool_dex`)
   - `wallets/{addr}/pnl` (all-time `token_stats[]`)
   - `wallets/{addr}/balances` and `wallets/{addr}/transfers`
   - Pools accept `include_composition=true`, which returns `base_token_balance` and `quote_token_balance`, the per-side reserves an AMM model needs.

   So there is **no indexer and no RPC**. It also makes "CoinGecko data at work" (a judging criterion) much stronger. Solana support on the wallet-level endpoints is **not confirmed** in the docs, so Task 0 is a go/no-go spike.
2. **Hackathon rules** (superteam listing, read 4 Dec):
   - CoinGecko API must be core; other APIs are welcome.
   - Must use Solana (on-chain data, or the user connects a wallet).
   - Built from 1 Dec: SID's first commit is 2 Dec 2026, so it complies.
   - Tools for "trading or managing money" belong in the Trading track, so the exit feature is framed as **market-depth research**.
   - Never commit keys. Leaked keys or fabricated results disqualify.
   - Deliverables: a live app, a public repo, a ≤3 min public video, and a README with setup, `.env.example`, "How Coingecko API is used", "How Solana is used" and 2–4 screenshots. CoinGecko data must be attributed wherever shown, per the brand guide (the logo is still missing).
   - The CoinGecko access form closes **12 Dec 23:59 UTC**. The listing gives no exact submission time: treat **15 Dec** as the cutoff and confirm in the Telegram group.
   - Judging: usefulness, CoinGecko data at work, execution (runs from the README), Solana integration, design/demo. The track lens is "original, accurate, shareable insight".
3. **The scheduled budget is tight.** `CG_SCHEDULED_MONTHLY_CAP=30000` (of 500,000). So trade history is mainly persisted as a **by-product of interactive fetches**. A small scheduled ingest is added only after Task 0 measures headroom.

## Decisions (user, 4 Dec 2026)

| Topic | Decision |
|---|---|
| Scope | Trimmed, CoinGecko-native. Wallets on token pages, wallet profiles with rule tags, liquidity depth (AMM + Jupiter), evidence in reports, watchlist and two dashboard alerts. Relationships are reduced to **one** signal (co-trading of tracked tokens) as a stretch. |
| Exit feature | **Liquidity depth research**: "How deep is this market?", slippage at $100 / $1k / $10k / $50k plus one optional custom USD size. Market-structure wording only, never "your position", and no trade buttons. |
| Keys | User gets a **Jupiter API key** (server-side `JUPITER_API_KEY`). **No RPC**: evidence links go to Solscan. |
| Order | **SIWS and watchlist first** (master-plan Phase 5), then the intelligence features. |
| Deferred | Full PnL engine (we only show CoinGecko's PnL, labelled as CoinGecko's), Sybil/cluster detection, graph visualisation, Telegram/email, multi-wallet liquidation, RPC verification, numeric "confidence" scores (we show evidence count and window instead: no invented numbers). |
| Excluded | Signing transactions, swaps, trade buttons, identity claims ("whale", "insider", "bot"). |

## Schedule (hard targets)

| Date | Work |
|---|---|
| 4 Dec | Task 0 spike plus Task 1 (attribution logo and compliance quick wins) |
| 5–6 Dec | Task 2: master-plan Tasks 5.1 and 5.2 (SIWS and watchlist) |
| 7 Dec | Tasks 3, 4 (wallet data layer, token "Who is trading") |
| 8 Dec | Tasks 5, 6 (tags and observations, wallet profile page) |
| 9 Dec | Tasks 7, 8 (liquidity depth, reports v3 with evidence) |
| **10 Dec** | **Demo-ready:** Task 9 (deploy and walk on production) |
| 11 Dec | Task 10 (dashboard alerts), Task 11 (co-trading signal, stretch), og:image and leftover bugs |
| **12 Dec** | **Feature freeze:** master-plan Phase 6 hardening. Confirm the CoinGecko access form is done (deadline 23:59 UTC). |
| 13–14 Dec | Task 12: master-plan Phase 7 plus the hackathon README checklist and video |
| 15 Dec | Submit |

If Task 0 returns **no-go** for Solana wallet endpoints, Tasks 5 and 6 shrink: profiles are built only from `top_traders` / `token trades` rows SID has seen, and the page says so. Nothing else moves.

## Global Constraints

- Migrations are expand-only (`backend/scripts/lint_migrations.py`). New migrations: `0006` is SIWS (master plan), `0007` is intelligence, `0008` is alerts (if needed).
- Every generated sentence passes `ADVICE_RE` (`backend/app/reports/narrative.py`). Add a test per new sentence module that runs `advice_words` over every branch's output. Never call a wallet a whale, insider, bot, sniper or manipulator.
- The CoinGecko and Jupiter keys stay server-side. Never log or print them. Never read `backend/.env`. `.env.example` gets `JUPITER_API_KEY=` (empty) and `JUPITER_BASE_URL`.
- Every upstream call goes through `cached_fetch` with a named `CachePolicy` in `backend/app/coingecko/policies.py` (Jupiter uses the same function with its own policy names and limiter).
- New interactive wallet and depth routes are charged per IP (`UPSTREAM_MISS`). Exempt only the existing tracked-token pattern (`exempt_upstream_misses(await is_tracked(...))`), and only for `/tokens/{mint}/wallets` and `/tokens/{mint}/depth`. `/wallets/{address}` is never exempt.
- Wallet addresses are validated like mints (reuse `valid_mint` in `backend/app/api/deps.py` via a `WalletAddress` alias).
- Money math in `Decimal` (AMM and aggregation). API fields are `float | None` like the existing schemas.
- Every new section has loading, empty, unsupported and upstream-error states. A failed part never fails the page (the `_attempt` pattern in `services/tokens.py`).
- `METHODOLOGY_VERSION` goes to `"1.3"`. `REPORT_SCHEMA_VERSION` goes to `3`. Schema v1 and v2 reports must still render.
- CoinGecko attribution on every page and section showing CoinGecko data. Show "Quote by Jupiter" next to Jupiter figures. Explorer links: `https://solscan.io/tx/{hash}`, `https://solscan.io/account/{addr}`.
- Regenerate the OpenAPI types after any API change (`scripts/export_openapi.py`, then `npm run gen:api`). Never hand-edit `schema.d.ts`.
- Process rules:
  - Run `bash scripts/check.sh --fast` from `C:/dev/solana_intelligence_desk` (uppercase drive).
  - Stage explicit paths only, never `git add -A`.
  - No Claude or Co-Authored-By lines in commits or PRs.
  - Feature branches, then a PR to `main`. The user deploys manually.
  - Never `docker compose down -v`.
  - Append to `docs/agent-log/YYYY-MM-DD.md` after each commit or decision.
- Frontend: read `frontend/AGENTS.md` and `node_modules/next/dist/docs/` before writing Next.js code. Keep the gecko-sol theme and the `components/ui/` primitives. No redesign.

## Review Focus

1. **Tokens CoinGecko won't profile.** Stablecoins, wSOL/SOL and tokens created before 1 Sep 2023 are refused by `top_traders`. The wallets section shows "Not available for this token: <reason>" and the page still renders. Test owner: Task 4 `test_token_wallets_unsupported_token_returns_reason`.
2. **Depth when a model doesn't apply.**
   - Concentrated-liquidity or unknown DEX: AMM `status="unsupported_pool_model"`.
   - No route: Jupiter `status="no_route"`.
   - Missing key: Jupiter `status="unavailable"`.
   - Every other status still renders, and no number is ever substituted.

   Test owner: Task 7 `test_depth_statuses_never_fabricate_numbers`.
3. **Odd wallet addresses.** A mint, a program id or garbage: invalid gives 422; a valid address with no trades gives 200 with an empty profile and a coverage note. Test owner: Task 6 `test_wallet_profile_empty_wallet_has_coverage_note`.
4. **Overlapping fetches insert the same trade twice.** The unique `trade_events.id` plus `ON CONFLICT DO NOTHING` prevents it. Test owner: Task 3 `test_persist_trades_is_idempotent`.
5. **Old reports after the v3 bump.** Stored v1 and v2 payloads still validate and render. Test owner: Task 8 `test_v2_payload_still_validates` and the Playwright spec opening a seeded v2 report.

---

## Task 0: Capability spike (go/no-go), 4 Dec

**Files:**
- Modify: `backend/scripts/capture_fixtures.py` (add the new endpoints)
- Create: `backend/tests/fixtures/coingecko/{token_top_traders,token_top_holders,wallet_trades,wallet_pnl,onchain_pool_composition}_*.json`, `backend/tests/fixtures/jupiter/quote_*.json`
- Create: `docs/capability-matrix.md`

- [ ] **Step 1: Capture each endpoint** against the real Analyst key on a **long-tail** token (pick from core, rank about 40–60), plus JUP and SOL:
  - CoinGecko: `top_traders?traders=20&include_address_label=true`, `top_holders?holders=40&include_pnl_details=true`, token `trades`, `wallets/{addr}/trades` (7 d), `wallets/{addr}/pnl?networks=solana`, `pools/{addr}?include=dex&include_composition=true`.
  - Jupiter: one quote-only call, token → USDC. Confirm the current base URL and path (`/swap/v1/quote` or v2 `/order` without a taker) from the Jupiter docs at execution time.
  - Scrub any key from the saved files.
- [ ] **Step 2: Record usage and pool models.**
  - Read `BudgetGuard.usage()` from dev Redis and record current scheduled usage per day. This decides whether a scheduled trade ingest fits under 30,000 a month.
  - List the `dex` ids seen in the core tokens' top pools, and classify each as `constant_product` or `unsupported` (CLMM/DLMM/whirlpool). Record the fee source for each: `pool_fee_percentage` or a documented default.
- [ ] **Step 3: Write `docs/capability-matrix.md`.** One row per endpoint: works on Solana yes/no, fields present, limits, latency, cache policy chosen.
  - **Go/no-go:** a long-tail token's trades map to wallet addresses, and at least one of those wallets returns `wallet trades` or `wallet pnl` on Solana.
- [ ] **Step 4: Commit** the fixtures and the matrix. Add an agent-log entry with the go/no-go result.

## Task 1: Compliance quick wins, 4 Dec

**Files:** `frontend/src/components/attribution/*`, `frontend/public/` (CoinGecko logo from brand.coingecko.com), `.env.example`, `frontend/e2e/attribution.spec.ts` (create if missing)

- [ ] Add the CoinGecko logo per the brand guide to `CoinGeckoAttribution`. A Playwright test asserts the logo and link on `/`, `/token/[mint]` and `/reports/[slug]`.
- [ ] Add `JUPITER_API_KEY=` and `JUPITER_BASE_URL=` to `.env.example`, with comments.
- [ ] Confirm with the user that the repo is (or will be) public before 15 Dec, and that the CoinGecko access form was filed. Log the answers.
- [ ] `check.sh --fast`, then commit.

## Task 2: SIWS sign-in and watchlist, 5–6 Dec

Execute **master-plan Tasks 5.1 and 5.2 exactly as written** (files, API, 16 named tests, Vitest and Playwright, manual wallet checks).

Deltas from this plan:
- The migration is `0006`. The SIWS `wallets` table keeps its name; the intelligence tables below never use the name `wallets`.
- Add `pynacl` to `backend/pyproject.toml`.
- Resolve the `TODO(Phase 5)` items:
  - `user_or_ip` keys on the session user.
  - `watchlist_source(session)` in `backend/app/worker/jobs.py` returns the watchlist mints.
- Add "Watchlist" to `frontend/src/components/layout/HeaderNav.tsx`, and render the connect button in the header.
- Produces for Task 10: `current_user` / `optional_user` deps and the `watchlist_items(user_id, mint)` table.

## Task 3: Wallet data layer, 7 Dec

**Files:**
- Modify: `backend/app/coingecko/client.py`, `backend/app/coingecko/policies.py`, `backend/app/config.py`
- Create: `backend/app/intelligence/__init__.py`, `backend/app/intelligence/trades.py`, `backend/app/models/trade_event.py`, `backend/app/models/observation.py`, `backend/migrations/versions/0007_intelligence.py`
- Modify: `backend/tests/stub_server.py` (a branch for each new path)
- Test: `backend/tests/unit/test_coingecko_wallet_endpoints.py`, `backend/tests/unit/test_trades_normalise.py`, `backend/tests/integration/test_trade_events.py`

**Interfaces:**
- Produces, client methods (all `-> Cached[Any]`, `priority` kwarg like the existing ones):
  - `token_top_traders(mint, *, sort="realized_pnl_usd_desc", limit=20)`
  - `token_top_holders(mint, *, limit=40)`
  - `wallet_trades(address, *, token: str | None = None)`
  - `wallet_pnl(address)`
  - `onchain_pool_composition(address)`

  The existing `onchain_token_trades(mint)` is reused.
- Produces, policies:

  | Policy | Fresh | Max stale |
  |---|---|---|
  | `token_top_traders` | 300 s | 2 h |
  | `token_top_holders` | 600 s | 6 h |
  | `wallet_trades` | 120 s | 1 h |
  | `wallet_pnl` | 600 s | 6 h |
  | `onchain_pool_composition` | 60 s | 2 h |

  Adjust these to the Task 0 matrix if it says so.
- Produces, `intelligence/trades.py`:
  - `@dataclass(frozen=True) class TradeEvent`: `id: str` (CoinGecko trade `data[].id`), `mint: str`, `pool_address: str | None`, `wallet: str` (`tx_from_address`), `kind: Literal["buy","sell"]`, `token_amount: Decimal`, `volume_usd: Decimal`, `block_time: datetime`, `tx_hash: str`, `source: str`.
  - `normalise_token_trades(raw: dict, mint: str) -> list[TradeEvent]`
  - `normalise_wallet_trades(raw: dict, wallet: str) -> list[TradeEvent]`
  - `async persist_trades(session, events) -> int`: insert `ON CONFLICT (id) DO NOTHING`, returns the count of new rows.
- Produces, migration `0007`:
  - `trade_events`: `id text PK`, `mint`, `pool_address null`, `wallet`, `kind`, `token_amount NUMERIC`, `volume_usd NUMERIC`, `block_time timestamptz`, `tx_hash`, `source`, `ingested_at`. Indexes on `(mint, block_time)` and `(wallet, block_time)`.
  - `observations`: `id bigserial`, `subject_type`, `subject_id`, `kind`, `value NUMERIC null`, `window text null`, `observed_at`, `methodology_version`, `source`, `evidence JSONB`. Index on `(subject_type, subject_id, observed_at)`. Append-only: there is no update path in code.
  - `liquidity_snapshots`: `mint`, `captured_at`, `reserve_usd NUMERIC`, `top_pool_reserve_usd NUMERIC`. PK `(mint, captured_at)`.

Steps (TDD, one commit at the end):
- [ ] respx tests for each client method: the right path and params, and a policy name exists for it.
- [ ] `test_normalise_token_trades_maps_fixture`: the Task 0 fixture gives the right count, `kind`, `Decimal` volumes, and anomalous trades (`is_anomalous=true`) dropped.
- [ ] `test_persist_trades_is_idempotent` (integration): the same events twice give 0 new rows the second time.
- [ ] Implement, add the migration (lint passes), add the stub-server branches, run `check.sh --fast`, commit.

## Task 4: "Who is trading this?" on token pages, 7 Dec

**Files:**
- Create: `backend/app/intelligence/wallet_activity.py`, `backend/app/services/wallets.py`, `backend/app/insights/wallets.py`
- Modify: `backend/app/api/v1/tokens.py`, `backend/app/domain/schemas.py`
- Create: `frontend/src/components/token/WalletActivity.tsx`
- Modify: `frontend/src/app/token/[mint]/page.tsx`
- Test: `backend/tests/unit/test_wallet_activity.py`, `backend/tests/unit/test_insights_wallets.py`, `backend/tests/integration/test_token_wallets_route.py`, `frontend/src/components/token/WalletActivity.test.tsx`

**Interfaces:**
- `summarise_traders(events: list[TradeEvent]) -> TraderSummary`
  - Per wallet: buys and sells (count and USD), `net_usd`.
  - Totals: `distinct_wallets`, `net_buyer_wallets`, `net_seller_wallets`, `top5_buy_share` (top-5 wallets' share of buy USD), `window_start`, `window_end`.
- `holder_concentration(raw_holders) -> HolderSummary`: `top10_pct`, `top40_pct`, `holders: list[HolderRow]`, `last_updated_at`.
- Route `GET /api/v1/tokens/{mint}/wallets` returns `TokenWallets{activity: TraderSummary | None, top_traders: list[TraderRow], holders: HolderSummary | None, read: list[Statement], unavailable: dict[str, str], as_of, stale}`.
  - `TraderRow` comes from `top_traders`: `address`, `label`, realized and unrealized PnL, buy and sell counts and USD, `explorer_url`.
  - The service persists the fetched trades with `persist_trades` (the by-product history) and writes one `observations` row of kind `token.wallet_concentration` (value = `top5_buy_share`, evidence = the top 5 wallets plus 3 sample tx hashes each).
- `wallet_read(summary, holders) -> list[Statement]` produces 1–3 sentences, for example: "Five wallets made 62% of the last 24 hours' buying." and "The ten largest holders own 48% of supply."

Steps:
- [ ] Test `summarise_traders` on a hand-built list: exact totals, ties ordered by USD then address, an empty list gives zero counts and `top5_buy_share=None`.
- [ ] Test `test_token_wallets_unsupported_token_returns_reason`: an upstream 400 or 422 from `top_traders` (stub) gives `unavailable["top_traders"]="not_supported_for_token"`, and the route returns 200.
- [ ] Test `test_wallet_read_has_no_advice_words` across every branch.
- [ ] Implement the backend. Wrap the route in `exempt_upstream_misses(await is_tracked(...))`. Regenerate OpenAPI.
- [ ] Frontend `WalletActivity`:
  - A client section loaded with TanStack Query after the main page, like `PoolsTable`, inside `SectionBoundary` + `Suspense`.
  - Shows a lede sentence, `BigFigure`s (distinct wallets, net buyers vs sellers, top-5 buy share, top-10 holder share) and a traders table. Each address is shortened, links to `/wallet/{address}`, and has a Solscan link.
  - CoinGecko `label` is shown as a "CoinGecko label" chip.
  - Vitest covers the empty, unsupported and stale states.
- [ ] `check.sh --fast`, commit.

## Task 5: Behaviour tags and the observation writer, 8 Dec

**Files:**
- Create: `backend/app/intelligence/tags.py`, `backend/app/intelligence/observations.py`
- Modify: `backend/app/insights/rules.py` (thresholds), `docs/methodology.md`
- Test: `backend/tests/unit/test_tags.py`, `backend/tests/integration/test_observations.py`

**Interfaces:**
- `@dataclass(frozen=True) class Tag`: `tag: Literal["accumulator","distributor","frequent_trader","large_trader","early_entrant"]`, `window: str`, `evidence_count: int`, `evidence: list[str]` (tx hashes, at most 10), `subject_mint: str | None`.
- `classify_wallet(trades: list[TradeEvent], *, now: datetime, pool_created: dict[str, datetime]) -> list[Tag]`: multi-label and deterministic. The rules and their thresholds live in `rules.py`:
  - `accumulator` / `distributor`: net USD for a token over 7 d is ≥ +$1,000 / ≤ −$1,000, with ≥2 trades in that direction (`NET_FLOW_MIN_USD = 1000`).
  - `frequent_trader`: ≥50 trades in 7 d (`FREQUENT_TRADES_7D = 50`).
  - `large_trader`: median trade ≥ $10,000 (`LARGE_TRADE_MEDIAN_USD = 10000`).
  - `early_entrant`: first buy of a token within 24 h of its top pool's `created_at`. Evaluated only when the pool was created inside the wallet-trades window (otherwise there is no coverage, so no tag).
- `async record_observation(session, *, subject_type, subject_id, kind, value, window, source, evidence) -> int`: insert only, and stamps `METHODOLOGY_VERSION`.

Steps:
- [ ] Tests, one per rule: at the threshold, just below it, and multi-label (accumulator plus early_entrant). Also `test_no_early_entrant_without_coverage`.
- [ ] `test_observations_are_append_only`: two classifications of the same wallet give two rows, and the first is unchanged.
- [ ] Implement it. Bump `METHODOLOGY_VERSION` to `"1.3"`. Document each rule, with its threshold and coverage caveat, in `docs/methodology.md` under "Wallet tags" (the `/methodology` page renders it).
- [ ] `check.sh --fast`, commit.

## Task 6: Wallet profile page, 8 Dec

**Files:**
- Create: `backend/app/api/v1/wallets.py` (register it in `backend/app/main.py`), plus a wallet-profile function in `backend/app/services/wallets.py`
- Create: `frontend/src/app/wallet/[address]/page.tsx`, `frontend/src/components/profile/{ProfileHeader,ProfileTags,TokenActivityTable,RecentTrades,CoverageNote}.tsx`
- Test: `backend/tests/integration/test_wallet_profile_route.py`, `frontend/e2e/wallet.spec.ts`

**Interfaces:**
- `GET /api/v1/wallets/{address}` returns `WalletProfile{address, activity: {trades_7d, tokens_7d, pools_7d, first_seen_window, last_trade_at, buy_usd_7d, sell_usd_7d, net_usd_7d, median_trade_usd}, tags: list[Tag], pnl: {total_realized_usd, total_unrealized_usd, tokens: list[TokenStat]} | None, recent_trades: list[TradeRow] (≤25), coverage: {window: "7d", trades_seen: int, source: "coingecko_wallet_trades"}, read: list[Statement], unavailable, as_of, stale}`.
- The route uses the `WalletAddress` dependency and the `READ` limit, and is **not** exempt from `UPSTREAM_MISS`. It persists trades, and writes one observation per tag (`wallet.tag.<name>`).
- PnL is labelled "Realized PnL (CoinGecko)", never computed by SID.

Steps:
- [ ] `test_wallet_profile_empty_wallet_has_coverage_note`, `test_wallet_profile_invalid_address_422`, `test_wallet_profile_pnl_unavailable_still_200`.
- [ ] Implement the backend, regenerate OpenAPI.
- [ ] Build the page.
  - Order: header (address, Solscan link, coverage), the read, tags with evidence counts (expandable to the tx links), the token activity table (rows link to `/token/{mint}`), recent trades, and a coverage and limitations note.
  - Include CoinGecko attribution.
- [ ] Playwright `wallet.spec.ts` against the stub: token page → click a trader → profile renders tags and trades.
- [ ] `check.sh --fast`, commit.

## Task 7: Liquidity depth (AMM model + Jupiter quote), 9 Dec

**Files:**
- Create: `backend/app/jupiter/__init__.py`, `backend/app/jupiter/client.py`, `backend/app/intelligence/depth.py`, `backend/app/services/depth.py`, `backend/app/insights/depth.py`
- Modify: `backend/app/config.py` (`JUPITER_API_KEY: SecretStr | None`, `JUPITER_BASE_URL`, `JUPITER_RATE_LIMIT_PER_MIN = 50`), `backend/app/coingecko/policies.py` (`jupiter_quote`: fresh 30 s, max stale 60 s), `backend/app/api/v1/tokens.py`, `backend/tests/stub_server.py` (a Jupiter route)
- Create: `frontend/src/components/token/LiquidityDepth.tsx`
- Test: `backend/tests/unit/test_depth_amm.py`, `backend/tests/unit/test_jupiter_client.py`, `backend/tests/integration/test_depth_route.py`, `frontend/src/components/token/LiquidityDepth.test.tsx`

**Interfaces:**
- `cp_sell_output(reserve_in: Decimal, reserve_out: Decimal, amount_in: Decimal, fee: Decimal) -> Decimal` implements `amount_eff = amount_in*(1-fee)`, `out = reserve_out*amount_eff/(reserve_in+amount_eff)`.
- `price_impact(reserve_in, reserve_out, amount_in, fee) -> Decimal` is the shortfall against the pre-trade spot price `reserve_out/reserve_in`, fee excluded and reported separately.
- `POOL_MODELS: dict[str, Literal["constant_product","unsupported"]]` and `DEFAULT_FEES: dict[str, Decimal]` are filled from the Task 0 matrix. An unknown DEX is `unsupported`.
- `JupiterClient.quote(input_mint, output_mint, amount_raw: int) -> Cached[Any]`:
  - quote-only, with the `x-api-key` header;
  - goes through `cached_fetch` and its own `RateLimiter` key;
  - never calls swap or transaction endpoints. A test asserts the only path used is the quote path.
- `GET /api/v1/tokens/{mint}/depth?usd=<optional 10..1_000_000>` returns `TokenDepth{sizes_usd: [100,1000,10000,50000] (+usd), quote_asset: "USDC", rows: list[DepthRow], pool: {address, dex, model, fee, fee_source}, read: list[Statement], quoted_at, as_of, stale}`.
- `DepthRow{size_usd, amm: {status: "ok"|"unsupported_pool_model"|"no_reserves", output_usd, impact_pct}, route: {status: "ok"|"no_route"|"unavailable"|"stale", output_usd, impact_pct, hops: int, quoted_at}, difference_pct}`.
- Sizes convert to raw token units with the token's `decimals` (from `onchain_token`) and `price_usd`.
- The AMM uses the top pool's `include_composition` balances, oriented base or quote toward the token.

Steps:
- [ ] AMM numerical tests against hand-computed reference cases:
  - 1,000,000 / 500,000 reserves, 0.25% fee, inputs 1, 1,000, 100,000 and 10,000,000;
  - zero fee;
  - an amount larger than reserves (output stays below `reserve_out`);
  - `amount_in=0` gives 0.
- [ ] `test_depth_statuses_never_fabricate_numbers`: a CLMM pool, a stub Jupiter 400 / no route and a missing key each give the right status with `output_usd=None`. Other rows are unaffected.
- [ ] `test_jupiter_client_quote_only`, plus a test that the key is never in logs (`caplog`).
- [ ] `test_depth_read_has_no_advice_words`. Wording: "Selling $10K at once would move the price about 12.6% in the top Raydium pool. Jupiter's route across 3 pools does better, at 4.1%."
- [ ] Implement. Route exemption as in Task 4. Regenerate OpenAPI.
- [ ] Frontend `LiquidityDepth`, "How deep is this market?":
  - The lede sentence.
  - A small line chart of impact % against size (both methods; `viz.tsx` primitives).
  - A table with a visible "Quoted at HH:MM:SS UTC" time.
  - A custom-size input (USD only, no "your position" wording).
  - The labels "Quote by Jupiter: an estimate, not a guaranteed fill" and "Model: constant-product pool".
  - Vitest covers every status.
- [ ] `check.sh --fast`, commit.

## Task 8: Reports v3 with evidence, 9 Dec

**Files:**
- Modify: `backend/app/domain/schemas.py`, `backend/app/reports/builder.py`, `backend/app/reports/narrative.py`, `backend/app/services/bundle.py`
- Modify: `frontend/src/app/reports/[slug]/page.tsx`
- Create: `frontend/src/components/reports/EvidenceList.tsx`
- Test: `backend/tests/unit/test_report_builder.py`, `backend/tests/unit/test_report_schema_compat.py`, `frontend/e2e/reports.spec.ts`

**Interfaces:**
- `REPORT_SCHEMA_VERSION = 3`. `ReportPayload.schema_version: Literal[1, 2, 3]`.
- `ReportPayload.evidence: list[EvidenceItem] = []`, where `EvidenceItem{id: str, kind: "trade"|"wallet"|"pool"|"quote"|"source", label, ref (tx hash / address / pool / URL), observed_at, source}`.
- `Statement` gains `evidence: list[str] = []` (ids into `ReportPayload.evidence`), with defaults so v1 and v2 stay valid.
- `TokenBundle` gains `wallets: TokenWallets | None` and `depth: TokenDepth | None`, collected with the same failure-tolerant `unavailable[part]` pattern.
- New sections, in this order:
  1. `summary`
  2. `market`
  3. `liquidity` (plus depth)
  4. `wallets` (activity, concentration, top traders' tags)
  5. `performance`
  6. `activity`
  7. `evidence`
  8. `notes` (coverage, methodology 1.3, sources)

  Reports can call `wallet_pnl` for at most 5 wallets (charged per IP as today).

Steps:
- [ ] `test_v2_payload_still_validates` (load a stored v2 dict) and `test_v3_every_wallet_statement_has_evidence`.
- [ ] `test_report_unchanged_after_new_observations`: generate, insert newer observations, read again, and the payload is byte-identical.
- [ ] Implement it, regenerate OpenAPI, and build `EvidenceList`: grouped, with Solscan links, the source and the observed time. Each statement with evidence gets a small "Evidence (n)" toggle.
- [ ] Playwright: generate a report on the stub stack → the evidence section lists trades with links. A seeded v2 report still opens.
- [ ] `check.sh --fast`, commit, then open a PR `feat/intel-expansion` → `main` and run `bash scripts/e2e.sh`.

## Task 9: Demo-ready on production, 10 Dec

- [ ] The user merges the PR and deploys (`docs/runbook.md`).
  - Add `JUPITER_API_KEY` to `/opt/sid/.env` (600) on the VPS. The user does this; the agent never sees the value.
  - Run the `0006` and `0007` migrations through the `migrate` service.
- [ ] Walk the new demo spine on production:
  1. Overview: unusual token
  2. Token page: the read, pools
  3. "Who is trading"
  4. Click a wallet: profile, tags, evidence
  5. "How deep is this market?" at $10K, AMM vs Jupiter
  6. Generate report: evidence section
  7. Sign in with Phantom: add to watchlist
- [ ] Check three tokens: one long-tail, JUP, and SOL (unsupported paths).
- [ ] Record `BudgetGuard.usage()` before and after the walk.
- [ ] Add an agent-log verification entry. Write `docs/handoff/2026-12-10.md`.

## Task 10: Watchlist alerts (dashboard only), 11 Dec

**Files:**
- Create: `backend/app/services/alerts.py`, `backend/migrations/versions/0008_alerts.py` (only if an index is needed)
- Modify: `backend/app/worker/jobs.py`, `backend/app/worker/settings.py`, `backend/app/worker/run_job.py`, `backend/app/api/v1/watchlist.py`, `frontend/src/app/watchlist/page.tsx`
- Test: `backend/tests/unit/test_alert_rules.py`, `backend/tests/integration/test_alerts_job.py`

**Interfaces:**
- `refresh_core_onchain` and `refresh_watch_rows` also write `liquidity_snapshots` (no extra upstream calls).
- New job `evaluate_alerts` (cron at :12 and :42, no upstream calls) computes, once per watched mint:
  - `alert.volume_surge`: `volume_vs_median >= 2.0`;
  - `alert.liquidity_drop`: reserve down ≥20% against the snapshot nearest to 24 h ago.

  Each is written as an observation (deduped: at most one per mint and kind per 6 h).
- `GET /api/v1/watchlist/alerts` (auth) returns the last 7 days of alert observations for the user's mints.

Steps: rule tests at and just below each threshold; the dedup test; a job test on fixtures. Then a watchlist page section "Recent changes" with sentences that pass `ADVICE_RE`. `check.sh --fast`, commit.

## Task 11 (stretch): Co-trading signal, 11 Dec

Only if Tasks 0–10 are merged and green by midday on 11 Dec.

- `co_trading_pairs(session, wallet, *, window=timedelta(minutes=10), min_tokens=3) -> list[CoTrader]` (in `backend/app/intelligence/relationships.py`) is pure SQL over `trade_events`.
- A pair counts when the other wallet traded the same token within ±10 min on ≥3 distinct tokens. Evidence: the paired tx hashes.
- Shown on the wallet profile as "Seen trading alongside", with the caveat "co-timing is not common ownership".
- Tests: exactly 3 tokens qualifies, 2 does not, and a trade outside ±10 min is ignored.

**Optional scheduled ingest.** Add it only if the Task 0 headroom allows: `ingest_top_trades`, every 2 h for the 10 most-traded core tokens (about 3,600 calls a month, `priority="scheduled"`).

## Task 12: Hardening and submission, 12–15 Dec

- **Run master-plan Phase 6 and Phase 7 as written.** Add to them:
  - the Review Focus tests above;
  - `og:image` for shared reports;
  - the open bugs: overview tiles counting 56, 57 or 58 tokens; the duplicate SOL base-asset notice; the backup cron on the VPS (user action).
- **README hackathon checklist** (each item must be present):
  - live URL;
  - setup and `.env.example`;
  - "How Coingecko API is used": an endpoint table including the wallet endpoints;
  - "How Solana is used": on-chain data, SIWS wallet sign-in, Solscan evidence, Jupiter depth quotes;
  - 2–4 screenshots or GIFs;
  - the statement "Built during the hackathon: first commit 2 Dec 2026";
  - the attribution;
  - a link to `docs/methodology.md` and `docs/capability-matrix.md`.
- **Video (≤3 min, public link):** the Task 9 demo spine, ending on "SID shows who is moving a token, how deep its market is, and the evidence behind every sentence."
- **Final checks:** gitleaks is clean; the repo is public; the submission is made on Superteam Earn (Analytics track) by 15 Dec. Confirm the exact cutoff time in the builders' Telegram group beforehand.

---

## Verification (whole plan)

- `bash scripts/check.sh` (full, not `--fast`) is green: ruff, mypy strict, pytest unit and integration, migration lint, OpenAPI drift, vitest, next build, gitleaks.
- `bash scripts/e2e.sh` is green, including the new `wallet.spec.ts`, reports evidence, the watchlist and attribution specs.
- Production walk (Task 9) on three tokens, with screenshots. Read every generated sentence (the 3 Dec lesson: tests missed 11 wording issues).
- Budget: the walk uses fewer than about 300 interactive calls, and scheduled usage projects under `CG_SCHEDULED_MONTHLY_CAP`.

## Execution

Subagent-driven (the user's standing preference): a fresh implementer per task and a fresh reviewer per task, with the lead integrating migrations, OpenAPI regeneration and the PR. Tasks 3 → 4 → 5 → 6 share interfaces and run in order. Task 7 can run in parallel with Tasks 5 and 6 (separate files, except `tokens.py` and `stub_server.py`: the lead merges those). Task 8 depends on 4, 5 and 7.
