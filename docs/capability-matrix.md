# Capability matrix (Task 0 spike, 2026-12-04)

Measured on 2026-12-04 against the real CoinGecko Analyst key and the Jupiter API, using
`uv run backend/scripts/capture_fixtures.py intel` (and `intel-extra`). Fixtures:
`backend/tests/fixtures/coingecko/` and `backend/tests/fixtures/jupiter/`. Per-call status and latency:
`backend/tests/fixtures/coingecko/_intel_capture_log.json`. Lists in fixtures are trimmed to 10 items.

Budget used: 26 CoinGecko calls (19 in `intel`, 2 in `intel-extra`, 5 untrimmed measurement calls whose
counts are quoted below), 3 Jupiter calls. Both keys were scrubbed and a leak check passed.

## Test subjects

| Role | Token | Mint |
|---|---|---|
| Long-tail | PYTH (`pyth-network`, category-list index 38, market cap rank 109, token launched Nov 2023) | `HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3` |
| JUP | Jupiter | `JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN` |
| SOL | wrapped SOL | `So11111111111111111111111111111111111111112` |

Note: the JUP mint in the task text was wrong. The real one is the value above (checked against
`coins_id_jupiter.json`). The first long-tail candidate (index 38) already passed, so no other was needed.

## 1. CoinGecko endpoints

Base `https://pro-api.coingecko.com/api/v3`, header `x-cg-pro-api-key`. `{OC}` = `/onchain/networks/solana`.

| Endpoint (params used) | Solana | HTTP | Key fields (exact names) | Limits observed | Latency | Cache policy (fresh / max_stale) |
|---|---|---|---|---|---|---|
| `{OC}/tokens/{mint}/top_traders?traders=20&include_address_label=true` | yes (PYTH, JUP). SOL: no | PYTH 200, JUP 200, **SOL 404** (`error_message: "Not found"`) | `data.attributes.traders[]`: `address`, `name`, `label`, `type`, `realized_pnl_usd`, `unrealized_pnl_usd`, `token_balance`, `average_buy_price_usd`, `average_sell_price_usd`, `total_buy_count`, `total_sell_count`, `total_buy_token_amount`, `total_sell_token_amount`, `total_buy_usd`, `total_sell_usd`, `explorer_url` | `traders=20` returned exactly 20. `include_address_label=true` gave 0 labels for PYTH (`name`/`label`/`type` all null), so do not rely on labels. Numbers are decimal strings, `total_*_count` is a string for some rows and an int for others, so coerce. All-time stats, not a window. Contains outliers (see below). | 4907 ms (cold), 2617 ms (JUP), ~600 ms later | 30 min / 2 h |
| `{OC}/tokens/{mint}/top_holders?holders=40&include_pnl_details=true` | yes | 200 | `data.attributes.last_updated_at`, `holders[]`: `rank`, `address`, `label`, `amount`, `percentage`, `value`, `average_buy_price_usd`, `total_buy_count`, `total_sell_count`, `unrealized_pnl_usd`, `unrealized_pnl_percentage`, `realized_pnl_usd`, `realized_pnl_percentage`, `explorer_url` | `holders=40` returned 40. **PnL fields were null for all 40 PYTH holders** (0 of 40 populated), and null for the JUP holder checked, even with `include_pnl_details=true`. Treat PnL as optional. | 615 ms / 492 ms | 30 min / 2 h |
| `{OC}/tokens/{mint}/trades` | yes | 200 | `data[]`: `id`, `type`, `attributes.{block_number, block_timestamp, tx_hash, tx_from_address, kind (buy/sell), from_token_address, to_token_address, from_token_amount, to_token_amount, price_from_in_usd, price_to_in_usd, price_from_in_currency_token, price_to_in_currency_token, volume_in_usd, is_anomalous, pool_address, pool_dex}`; `meta.next_cursor` | Default page = 300 trades (about 8.5 min of PYTH flow, 10:22 to 10:30), `next_cursor` present. **The token trades response included `pool_address` and `pool_dex` here**, contrary to the pool-trades fixture which lacks them. `tx_from_address` is the wallet. 289 KB per page, so trim before storing. | 966 ms | 1 min / 5 min |
| `{OC}/wallets/{addr}/trades` (no params) | yes | 200 | same trade object as above (`pool_address`, `pool_dex`, `tx_from_address`, `kind`, `volume_in_usd`...); `meta.next_cursor` | Default window is the last 7 days (docs). `per_page` 1..300, default 100 (300 verified). `from` and `to` must be sent together, max 30-day span, otherwise 400 (docs, not tested). `cursor` paginates. `token=` filter exists (docs). Wallet `CYSs...` (top PYTH trader) returned `data: []` (39 bytes): a top trader can have no trade in the 7 d window. Wallet `HYe4...` returned 300 trades spanning only about 28 s (bot-like). | 335 ms (empty), 782 ms (100 rows) | 5 min / 30 min |
| `/onchain/wallets/{addr}/pnl?networks=solana` (note: no `/networks/solana` in the path) | yes | 200 | `data.attributes`: `wallet_address`, `total_realized_pnl_usd`, `total_unrealized_pnl_usd`, `total_tokens`, `networks[]` (`network`, `realized_pnl_usd`, `unrealized_pnl_usd`, `tokens`), `token_stats[]` (`network`, `address`, `name`, `symbol`, `decimals`, `realized_pnl_usd`, `unrealized_pnl_usd`, `average_buy_price_usd`, `average_sell_price_usd`, `total_buy_count`, `total_sell_count`, `total_buy_token_amount`, `total_sell_token_amount`, `total_buy_usd`, `total_sell_usd`) | Large: 49 KB and 58 KB with `token_stats` trimmed to 10 in the fixture, so the raw response is bigger (`total_tokens` was 96 and 380). All-time. Sorted by realized PnL, so ordering is not by recency. | 758 ms / 335 ms | 1 h / 6 h |
| `{OC}/pools/{addr}?include=dex&include_composition=true` | yes | 200 | `data.attributes`: `base_token_balance`, `quote_token_balance`, `base_token_liquidity_usd`, `quote_token_liquidity_usd`, `base_token_price_usd`, `quote_token_price_usd`, `base_token_price_quote_token`, `quote_token_price_base_token`, `pool_fee_percentage`, `reserve_in_usd`, `address`, `name`, `pool_name`, `pool_created_at`, `volume_usd.*`, `transactions.*`; `data.relationships.dex.data.id`; `included[].attributes.name` | `base_token_balance` and `quote_token_balance` were present for all 5 pools tried (`raydium-clmm`, `meteora`, `raydium`, `pumpswap`, and the SOL/Monero junk pool). These are human units (decimals applied). `include_composition=true` adds the balances only. Pool lists (`/tokens/{mint}/pools`, `top_pools`) do NOT carry the balances. | 285 to 323 ms | 2 min / 10 min |
| `{OC}/tokens/{mint}/pools` | yes | 200 | pool list, each with `pool_fee_percentage`, `relationships.dex.data.id` | 10 pools (PYTH, JUP) | 441 to 474 ms | existing policy |
| `{OC}/tokens/multi/{30 mints}?include=top_pools` | yes | 200 | `included[]` pools | 30 mints fine (existing cap is 50) | 674 ms | existing policy |

### Data-quality warnings (affect wallet intelligence design)

- Top trader `CYSsQsbx...` for PYTH shows realized PnL of about $160 M from 2 sells of 11 PYTH (average sell price
  about $14.6 M). The wallet-level `total_realized_pnl_usd` repeats the figure ($160,537,924). This is bad upstream
  data from one mispriced trade. Any ranking by PnL must sanity-check (for example cap by `total_sell_usd` against
  token volume, or exclude `is_anomalous` trades and implausible average prices).
- `top_traders` has no recency window, so it ranks all-time. A top trader may be inactive (empty 7 d trades).
- SOL-paired junk pools: the SOL `/tokens/{SOL}/pools` top pool is a `MONERO / SOL` pool whose `reserve_in_usd`
  is $2.18 B with a SOL balance of 1.4 (nonsense). Do not use the SOL pool list for depth. Pick pools by sane
  `reserve_in_usd` relative to the balances.
- Wallet trade lists can be dominated by bots (300 trades in 28 s).
- Wallet trade ordering (verified live 2026-12-04, one call to `wallets/{addr}/trades` for a busy wallet): a full page of 100 rows is **newest first** (`block_timestamp` strictly descending, `meta.next_cursor` present), so a truncated page is the latest 100 trades. The 100 rows spanned only 15 seconds.

## 2. Pool models (for the constant-product depth model)

DEX ids seen: union of all fixtures plus this capture (30 core mints, top pools): `meteora` 22 pools, `raydium-clmm` 17,
`orca` 9, `pumpswap` 4, `raydium` 3, `zerofi` 2, `pancakeswap-v3-solana` 1, `jup-lend-amm` 1.
Census file: `_intel_dex_census.json`.

**`pool_fee_percentage` is almost always null.** It is populated only when CoinGecko can parse it from the pool
name (seen only on `raydium-clmm` as `0.25` / `1` / `0.05`, i.e. from names like `PYTH / SOL 0.25%`). In the
30-mint census 0 of 26 pools had it. Plan on a documented default per DEX; use `pool_fee_percentage` when
non-null (it is a percent, `0.25` means 0.25%).

| `dex` id | Model | Classification | Fee used | Fee source | Balances via `include_composition` |
|---|---|---|---|---|---|
| `raydium` | AMM v4 / CPMM (x*y=k) | `constant_product` | 0.25% default | https://docs.raydium.io/products/amm-v4/fees and https://docs.raydium.io/products/cpmm/fees (CPMM rate comes from `AmmConfig.trade_fee_rate`, `2500` = 0.25%, admin-mutable) | yes (`Warren / BRK.Bx`: base 2,088,191, quote 67.6) |
| `pumpswap` | x*y=k AMM | `constant_product` | 0.30% (0.20% LP + 0.05% protocol + 0.05% creator on canonical pools); lower bound 0.25% | third-party, widely reported: https://defillama.com/protocol/pumpswap and https://deepwiki.com/pump-fun/pump-public-docs. Fees are market-cap tiered (higher for tiny coins), so this is an estimate. No official fee page reachable. | yes (`CLAUDIA / SOL`: base 24,442,094, quote 3,490.3) |
| `raydium-clmm` | concentrated liquidity | `unsupported` | n/a (fee tier in pool name, seen 0.25%) | https://docs.raydium.io/reference/fee-comparison | yes, but balances are not constant-product reserves |
| `orca` | Whirlpool CLMM | `unsupported` | n/a | Orca Whirlpools are concentrated liquidity | not captured |
| `meteora` | DLMM (bin) or DAMM v1/v2 under one dex id | `unsupported` (cannot tell DLMM from DAMM from the dex id alone; DAMM v1 has an x*y=k mode, https://docs.meteora.ag/overview/products/damm-v1/what-is-damm-v1) | n/a | n/a | yes (JUP/SOL: base 3,279,009, quote 12,255) |
| `zerofi` | proprietary / oracle-based market maker | `unsupported` | n/a | n/a | not captured |
| `pancakeswap-v3-solana` | CLMM | `unsupported` | n/a | n/a | not captured |
| `jup-lend-amm` | lending-venue AMM | `unsupported` | n/a | n/a | not captured |
| bonding curves (pump.fun, Raydium LaunchLab) | not seen as a `dex` id in fixtures | `unsupported` | n/a | n/a | n/a |

Practical impact: for a typical long-tail token most top pools are `raydium-clmm`, `orca`, `meteora`, so the
constant-product model covers only `raydium` and `pumpswap` pools. PYTH had no constant-product pool in its top 10.
The "liquidity depth" section must therefore fall back to Jupiter's quote as the primary depth source and show the
AMM model only when a supported pool exists.

## 3. Jupiter (quote only)

Current docs: https://developers.jup.ag/docs/swap (dev.jup.ag redirects there with a 301). Swap API V2 is current.
V1 (Metis) is described as no longer actively maintained but still answered on 2026-12-04.

**Recommended (V2, quote only: `taker` omitted so `transaction` is `null` and no swap is built)**

```
GET https://api.jup.ag/swap/v2/order
    ?inputMint=<token mint>&outputMint=EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v&amount=<raw input units>
header: x-api-key: <JUPITER_API_KEY>
```

Fixtures: `quote_v2_order_longtail.json` (PYTH, 21,915,078,404 raw = about $1,000) and `quote_v2_order_jup.json`. Both HTTP 200,
681 to 1305 ms. `slippageBps` etc. are optional overrides that force `mode: "manual"`; omit them.

Fields to use:

| Need | Field |
|---|---|
| Output amount (USDC, 6 decimals, raw string) | `outAmount` (string). Divide by 1e6. After fees, before slippage. |
| Input amount echoed | `inAmount` |
| Price impact | `priceImpact` (number, percent, e.g. `-0.5637`) and `priceImpactPct` (string, fraction, e.g. `"-0.005637"`). Negative means a loss versus USD value. It includes the fee (`feeBps` 10 here), so it is not pure curve impact. |
| USD values | `inUsdValue`, `outUsdValue`, `swapUsdValue` |
| Route hops | `routePlan[]`: `percent`, `bps`, `usdValue`, `swapInfo.{ammKey, label, inputMint, outputMint, inAmount, outAmount}`. Hop count = `routePlan.length`; split routes appear as several entries with `percent` summing to 100. |
| Venue | `router` (`jupiterz`, `metis`, `dflow`, `okx`), `swapType` (`rfq`, `aggregator`), `mode` |
| Fees | `feeBps`, `feeMint`, `platformFee` |
| Quote id / timing | `requestId`, `quoteId`, `totalTime` |

Both V2 samples were RFQ (`router: jupiterz`) with a single hop, so a route may be a market-maker quote rather than an AMM
path. For a depth section, prefer a derived impact (compare `outUsdValue` or `outAmount` against `inUsdValue`) and treat
`router`/`routePlan[].swapInfo.label` as informational. If AMM-only routing is needed, `excludeRouters` is an
optional override (docs; not tested).

**V1 (also works, fixture `quote_v1_longtail.json`, 412 ms)**: `GET https://api.jup.ag/swap/v1/quote?inputMint=&outputMint=&amount=&slippageBps=50`.
Fields: `outAmount`, `otherAmountThreshold`, `priceImpactPct` (string, positive `0.00656`; unit differs from V2), `routePlan[].swapInfo.{ammKey,label,inAmount,outAmount}`
with `percent`, `swapUsdValue`, `contextSlot`, `timeTaken`, `mostReliableAmmsQuoteReport.info`. Use V2 as primary and treat V1 as a fallback
only. The sign and unit of price impact differ between V1 and V2, so normalise on one version.

Limits (docs): keyless 0.5 req/s, free key 1 req/s, Developer plan 10 req/s. Recommended cache for the depth section: 60 s fresh /
10 min max stale, keyed by (mint, notional bucket). Cold quote latency was 0.4 to 1.3 s.

## 4. Scheduled CoinGecko usage (estimated from code, unverified against production)

Docker is stopped and no production figure was supplied, so this is computed from `backend/app/worker/settings.py` (cron)
and `backend/app/worker/jobs.py` + `services/` (calls per run). Scheduled calls use `force=True` (they bypass the cache).
Assumes `CORE_SET_SIZE=100`, a full watch set (`WATCH_REFRESH_CAP=10`, fed by the watchlist source, which counts watchers per token), and `MULTI_MAX_ADDRESSES=50`.

| Job | Schedule | Calls per run | Runs/day | Calls/day |
|---|---|---|---|---|
| `refresh_core_market` | every 5 min | 1 (`coins/markets` category, 100 rows) | 288 | 288 |
| `refresh_core_onchain` | every 10 min | 2 (`tokens/multi`, 100 mints / 50) | 144 | 288 |
| `refresh_watch_rows` | :07 and :37 | 0 with an empty watch set; with a watch set 1 market + 1 multi | 48 | counted in the watch-set line below |
| `refresh_token_registry` | 00:00 | 2 + stablecoin category pages (1 to 3) | 1 | 3 to 5 |
| `refresh_volume_baselines` | 00:30 | about 1 per token, plus up to 2 lookups for tokens without a CoinGecko id | 1 | about 100 to 300 |
| `refresh_watch_set` | :05 and :35 | 0 (reads the database only) | 48 | 0 |
| watch set (10 slots) | `refresh_watch_rows` 48 runs/day x (1 market + 1 multi) = 96, a fixed cost for any non-empty watch set, plus 10 to 30 of baselines (about 1 per token, plus lookups) | see left | n/a | about 106 to 126 |

Total about 786 to 1,096 calls/day (680 to 970 for the core jobs, plus 106 to 126 for a full watch set: 96 for `refresh_watch_rows` and 10 to 30 for baselines), so about **23,600 to 32,900 per 30 days** against `CG_SCHEDULED_MONTHLY_CAP=30000`.
The watchlist feeds the watch set, so signed-in users can add scheduled work. `WATCH_REFRESH_CAP` defaults to 10 (hard universe 110: 100 core + 10 watch, ranked by watcher count), and a non-empty watch set costs about 96 calls a day for `refresh_watch_rows` (1 market + 1 multi, 48 runs; the same whether it holds 1 or 10 tokens) plus about 1 to 3 baseline calls per slot, so a full set of 10 is about 106 to 126 a day, not 5 per slot. Raising the cap needs headroom under `CG_SCHEDULED_MONTHLY_CAP`; check `BudgetGuard.usage()` first.
Central estimate (about 910/day, about 27,000/month) leaves only about 3,000/month (about 100/day) of headroom under 30,000, and the upper end exceeds the cap by about 2,900. `BudgetGuard` stays the hard stop, but it would then hold back scheduled calls late in the month. Recommendation: set `CG_SCHEDULED_MONTHLY_CAP=60000` on the VPS (well inside the 500k Analyst plan). The estimate is from code and unverified against production usage.

Consequence: a scheduled wallet-trade ingest at one call per tracked token per run does not fit unless the cadence is daily
or slower (100 tokens once a day = 3,000/month). Hourly would be 72,000/month. Wallet intelligence should be on-demand
(interactive budget, cached with the TTLs above) with at most a daily scheduled warm-up for a handful of tokens.
Verify with `BudgetGuard.usage()` in production before committing to any scheduled ingest.

## 5. Decision

**GO.**

Evidence for the stated go/no-go test:
1. A long-tail token's (PYTH, rank 109) `trades` returned 300 trades, each with `tx_from_address`, so trades map to wallet
   addresses (40 distinct wallets in the 300-trade page; `top_traders` gave 20 more addresses).
2. Wallet `HYe4vSaEGqQKnDrxWDrk3o5H2gznv7qtij5G6NNG8WHd` (a PYTH trader) returned HTTP 200 from `wallets/{addr}/trades` (300 rows with
   `per_page=300`) and from `wallets/{addr}/pnl?networks=solana` (200, 380 tokens). A second wallet `CYSs...` also returned 200 on PnL.
3. `include_composition` returns reserve balances, and Jupiter V2 `/order` returns a quote-only answer (`transaction: null`).

Constraints the build must respect: SOL `top_traders` is 404 and wrapped/stable tokens must be gated; labels and holder PnL
are mostly null; `pool_fee_percentage` is mostly null; only `raydium` and `pumpswap` are constant-product, so depth leans on the Jupiter quote;
PnL outliers need a sanity filter; scheduled usage leaves limited headroom, so keep wallet calls on demand.
