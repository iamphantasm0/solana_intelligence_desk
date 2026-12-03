# CoinGecko integration: measured findings (Task 0.1 spike)

Measured on 2026-12-02 ~18:07 UTC with the Analyst Pro key, base URL `https://pro-api.coingecko.com/api/v3`, header `x-cg-pro-api-key`. All endpoints in the plan's map returned 200; none is plan-gated. Fixtures: `backend/tests/fixtures/coingecko/*.json` (lists trimmed to 5; regenerate with `uv run backend/scripts/capture_fixtures.py`, rate-limit test with `... burst`). Total spike usage: about 600 calls (43 capture + 13 probe + 4 header probe + 516 burst).

Test subjects: SOL `solana` / wSOL `So11111111111111111111111111111111111111112`; JUP `jupiter-exchange-solana` / `JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN`; BONK `bonk` / `DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263`; on-chain-only `F48FcVZSX7yj17mN8ig4GQKY6gM4QK3gzRgxTrTegam4` ("Warren", `coingecko_coin_id: null`, confirmed absent from `/coins/list`), its pool `3xwCGDWimy9xYBiWBbjwfhsSMsVbVdGMFeapBBbve391`; pool under test = SOL's top pool `uuWsyu7hG5dxzjtMNeh9U3SCsh2uDLEnprh59DQxwmm`.

## Answers to the 11 questions

1. **Registry.** `/coins/list?include_platform=true` returns 200, 21,100 coins, 3.85 MB decoded (gzip on the wire). 7,029 coins have `platforms.solana` (299 platform keys overall; the only Solana-like key is exactly `solana`). Native SOL has `platforms: {}` (no mint). The registry must map wSOL mint to coin id `wrapped-solana` and special-case `solana` (native SOL).
2. **Category.** `category=solana-ecosystem` is valid and `per_page=100` returns exactly 100 rows (99 of them have a Solana mint; the missing one is native `solana`).
3. **`tokens/multi` limit = 50 addresses.** 30 OK, 50 OK, 51 returns HTTP 400 `{"status":{"timestamp":"...","error_code":400,"error_message":"maximum 50 addresses allowed"}}` (fixture `error_tokens_multi_over_limit.json`). Unknown/untracked addresses are silently omitted (200, fewer `data` items), not an error.
4. **Top pools.** Yes, in `included[]` (type `pool`), linked by `data[i].relationships.top_pools.data[].id`. Per pool: `attributes.reserve_in_usd` (string), `attributes.volume_usd.h24` (string), `attributes.transactions.h24.buys` / `.sells` (int). Note: in the `multi` call only 1 top pool per token is returned (30 tokens gave 26 distinct included pools); the single-token call `tokens/{mint}?include=top_pools` gave 3, and `tokens/{mint}/pools` gives up to 20. See the buy/sell perspective warning below.
5. **Token `volume_usd.h24`** exists on `data[].attributes.volume_usd.h24`, type **string** (e.g. `"2528355575.18761"`). It is aggregated across all of the token's pools.
6. **`market_chart?days=8&interval=daily`**: 9 points per series. Timestamps are UTC midnight (`2026-11-25T00:00:00Z` ... `2026-12-02T00:00:00Z`) plus one final point at the current time (`2026-12-02T18:05:40Z`). The final point is a live rolling 24h snapshot, not a calendar day: SOL final volume 2,255,502,061 vs `/coins/markets` `total_volume` 2,255,016,280 at the same moment. Each series value is a rolling-24h figure sampled at that timestamp, so the midnight point stamped D+1 covers calendar day D (inference from the rolling-24h behaviour). Rule: drop the final point (the last item whose timestamp is not midnight), then the last 7 midnight points are the 7 most recent complete UTC days. Edge: if the call runs just after 00:00 the last two points can both be near midnight; test `ts % 86_400_000 == 0` rather than position alone.
7. **Token OHLCV `day` is available on Analyst** (200). Shape: `data.attributes.ohlcv_list = [[ts_s, open, high, low, close, volume_usd], ...]` (ts in seconds, **newest first**, floats, volume index **5**), plus `meta.base` and `meta.quote`. **Caveat:** the candles come from the token's single top pool, not the token aggregate, and index 0 is today's partial day. JUP: today's candle 580,838 and 12-01 candle 1,337,996 vs token `volume_usd.h24` 3,507,153 (and CoinGecko aggregate 42.7M). For SOL the top pool is a bogus/new MONERO/SOL pool (812,780 for 12-02). `limit` works (8 returned for `limit=8`; `limit=500` returned 183, i.e. all available history).
8. **Pool OHLCV `hour`**: `/onchain/networks/solana/pools/{pool}/ohlcv/hour?aggregate=1&limit=100&currency=usd` returns 200. `aggregate=4` also works (4h candles). `limit=1000` accepted (returned all 14 available for this new pool). Shape identical to Q7: `data.attributes.ohlcv_list` of `[ts_s, o, h, l, c, volume]`, newest first, plus `meta.base/quote`. `/pools/{pool}/ohlcv/day` also works.
9. **Trades**: both exist. `/onchain/networks/solana/tokens/{mint}/trades` returns 200 (`data[]` of type `trade`; `attributes`: `pool_address`, `pool_dex`, `block_number`, `block_timestamp` (ISO string), `tx_hash`, `tx_from_address`, `kind` (`buy`/`sell`), `from_token_address`, `to_token_address`, `from_token_amount` / `to_token_amount` (strings), `price_from_in_usd`, `price_to_in_usd` (strings), `volume_in_usd` (string), `is_anomalous` (bool); `meta.next_cursor` string or null). The pool variant has the same attributes minus `pool_address`/`pool_dex`. Payloads are large (180-310 KB, ~300 trades), so keep them out of the scheduled path.
10. **`/coins/markets?ids=` with 50 ids**: 200, all 50 rows returned (`vs_currency` required).
11. **Rate limit**: normal 200 responses carry **no** rate-limit or credit headers (full list below). 520 `/ping` calls at concurrency 20: 516 sent in 7.5 s, **487 x 200, 29 x 429**. The first 429 came at request 506. The Analyst quota is 500/min as a fixed minute window; this minute's earlier probe calls (about 14) counted, so 501 calls got through before the first 429. The 429 body is the plain text `Throttled` (not JSON), with headers `x-ratelimit-limit: 500`, `x-ratelimit-remaining: 0`, `x-ratelimit-reset: 2026-12-02 18:09:00 +0000` (the next whole minute, UTC). There is **no `Retry-After`**. After about 45 s a fresh call succeeded. Stopping at 10 429s was not exact: with concurrency 20, in-flight requests overshoot (29 429s in total).

## Response headers (200, all endpoints)

Names seen: `access-control-*` (5), `cache-control`, `cf-cache-status`, `cf-ray`, `connection`, `content-encoding`, `content-length`, `content-security-policy`, `content-type`, `cross-origin-opener-policy`, `cross-origin-resource-policy`, `date`, `etag`, `permissions-policy`, `referrer-policy`, `server` (cloudflare), `vary`, `x-content-type-options`, `x-frame-options`, `x-permitted-cross-domain-policies`, `x-request-id`, `x-runtime`, `x-xss-protection`. Extras: `/coins/markets` adds `per-page`, `total`; `market_chart` adds `x-data-source`. No `x-ratelimit-*`, no credit counters, no `retry-after` on success. `cache-control` is `max-age=30, public, s-maxage=30` on data endpoints (CDN may serve a 30 s-old copy; `cf-cache-status` was `EXPIRED`/`BYPASS` here), so TTLs under 30 s buy nothing. The 429 headers are the only place `x-ratelimit-*` appear, so the client must keep its own counter (BudgetGuard) and cannot read remaining quota from normal calls. A saved sample is in `_response_headers_sample.json` (contains a request id only, no key).

## Per-endpoint detail

Number types: CoinGecko REST `/coins/*` returns JSON numbers (floats/ints; nulls possible, e.g. `max_supply`, `roi`). On-chain (GeckoTerminal) endpoints return **numbers as strings** (prices, volumes, reserves, fdv, supply) and counts as ints. Parse with `Decimal`/`float` defensively; fields can be `null` (e.g. `market_cap_usd` is null for unlisted tokens and for `/pools/{addr}`).

| Endpoint (exact path and params that worked) | Status | Key paths used (observed type) | Notes |
|---|---|---|---|
| `/ping` | 200 | `gecko_says` (str) | No rate headers. |
| `/coins/list?include_platform=true` | 200 | `[].id` str, `[].symbol` str, `[].name` str, `[].platforms.solana` str (mint) | 3.85 MB, 21,100 coins, 7,029 with `solana`. `platforms` is `{}` for native SOL; test truthiness of `platforms.solana`. |
| `/coins/markets?vs_currency=usd&category=solana-ecosystem&per_page=100&price_change_percentage=24h,7d` | 200 | `[].id`, `.symbol`, `.name`, `.image`, `.current_price` float, `.market_cap` int/null, `.market_cap_rank` int/null, `.total_volume` int, `.price_change_percentage_24h` float, `.price_change_percentage_24h_in_currency`, `.price_change_percentage_7d_in_currency` float/null, `.last_updated` ISO str, `.max_supply` null | 100 rows, 89 KB. The set includes non-Solana-native names (tether, usdc, wrapped-bitcoin: they are Solana-ecosystem tagged). `vs_currency` required. |
| `/coins/markets?vs_currency=usd&ids=<50 ids>` | 200 | same row shape | 50 of 50 returned. |
| `/onchain/networks/solana/tokens/multi/{a,b,...}?include=top_pools` | 200 (<=50), **400 at 51** | `data[].attributes.{address, name, symbol, decimals int, coingecko_coin_id str/null, price_usd str, fdv_usd str, market_cap_usd str/null, total_reserve_in_usd str, volume_usd.h24 str}`; `data[].relationships.top_pools.data[].id`; `included[]` (type `pool`) `.attributes.{address, name, reserve_in_usd str, volume_usd.h24 str, transactions.h24.{buys,sells,buyers,sellers,unique_traders} int, price_change_percentage.h24 str, pool_created_at}`; `included[].relationships.{base_token,quote_token,dex}.data.id` | 50 addrs = 102 KB. 1 top pool per token here. `volume_usd` and `transactions` have keys m5, m15, m30, h1, h6, h24. `market_cap_usd` for wSOL equals `fdv_usd` (1.0e9, nonsense for SOL, do not display). |
| `/coins/solana/market_chart?vs_currency=usd&days=8&interval=daily` | 200 | `prices`, `market_caps`, `total_volumes`: `[[ts_ms int, value float], ...]` | 9 points, see Q6. 422 `{"error":"Missing parameter vs_currency"}` without `vs_currency`. |
| `/coins/{id}/market_chart?vs_currency=usd&days=N` (no interval) | 200 | same | `days=1`: 289 pts, 5-min spacing (a few 1-min); `days=7`: 169 pts, hourly; `days=30`: 721 pts, hourly; `days=90`: 2161 pts, hourly (some 6-min gaps at the oldest end); `days=365`: 366 pts, daily (00:00 UTC, last point is current time). 90d is 222 KB. |
| `/coins/{id}?localization=false&tickers=false&community_data=false&developer_data=false` | 200 | `id`, `symbol`, `name`, `asset_platform_id`, `platforms.solana`, `detail_platforms.solana.{decimal_place, contract_address}`, `categories[]`, `description.en`, `links.{homepage[], twitter_screen_name, telegram_channel_identifier, repos_url.github[], blockchain_site[]}`, `image.{thumb,small,large}`, `market_cap_rank`, `market_data.*`, `last_updated` | Trimmed params give ~30 KB; default params give 99 KB (adds `tickers`, `localization`). Always pass the trimming params. `links.homepage` can be `[]` (JUP) or `[""]`. |
| `/onchain/networks/solana/trending_pools` | 200 | `data[].attributes.{address, name, reserve_in_usd str, volume_usd.h24 str, transactions.h24.{buys,sells} int, price_change_percentage.h24 str, fdv_usd str, market_cap_usd str/null, pool_created_at}`; `data[].relationships.{base_token,quote_token,dex}.data.id` (token ids are `solana_<mint>`) | 20 pools per call, 34 KB. `include=base_token,dex` is accepted (adds `included[]`, 40 KB). |
| `/onchain/networks/solana/tokens/{mint}` | 200 | as multi `data[]` item (single object `data`), plus `launchpad_details` for launchpad tokens | Unlisted token: `coingecko_coin_id` null, `market_cap_usd` null, `volume_usd.h24` still a string. |
| `/onchain/networks/solana/tokens/{mint}/info` | 200 | `data.attributes.{name, symbol, image.{thumb,small,large}, websites[], twitter_handle, telegram_handle, discord_url, description, gt_score float, holders.count int, holders.distribution_percentage.{top_10,11_20,21_40,rest} str, mint_authority, freeze_authority, is_honeypot str ("unknown"), categories[]}` | Many nullable fields. `twitter_handle` can be garbage (a status path). |
| `/onchain/networks/solana/tokens/{mint}/pools` | 200 | `data[]` pool objects as in trending (`reserve_in_usd`, `volume_usd.h24`, `transactions.h24`) | 20 pools, ~32 KB. |
| `/onchain/networks/solana/pools/{addr}` | 200 | `data.attributes.{address, name, pool_name, reserve_in_usd str, volume_usd.h24 str, transactions.h24.*, fdv_usd, market_cap_usd null, pool_fee_percentage null, locked_liquidity_percentage str}`; `include=base_token,quote_token,dex` accepted | |
| `/onchain/networks/solana/pools/{addr}/ohlcv/hour?aggregate=1&limit=100&currency=usd` | 200 | `data.attributes.ohlcv_list[[ts_s,o,h,l,c,v]]`, `meta.base/quote` | newest first. |
| `/onchain/networks/solana/tokens/{mint}/ohlcv/day?limit=N` | 200 | same list shape | top-pool-only volumes, see Q7. |
| `/onchain/networks/solana/tokens/{mint}/trades`, `.../pools/{addr}/trades` | 200 | see Q9 | 180-310 KB. |
| `/search?query=jup` | 200 | `coins[].{id, name, symbol, api_symbol, market_cap_rank int/null, thumb, large}`; also `exchanges[]`, `categories[]`, `rwas[]`, `icos[]`, `nfts[]` | No mint in results; map id to mint through the registry. |
| `/onchain/search/pools?query=bonk&network=solana` | 200 | `data[]` pool objects (as trending) | |

## Surprises and warnings

1. **Buy/sell perspective flips on token endpoints.** For pool `uuWsy...` the pool endpoint says h24 `buys 165, sells 44`. The pool's actual trades (209 in 24h, all of them returned) are 165 buys and 44 sells, so the pool endpoint is right. The same pool read through `tokens/multi` `included[]`, `tokens/{wSOL}/pools` or `top_pools` says `buys 44, sells 165`. The pool is MONERO(base)/SOL(quote); queried through the quote token, `buys`/`sells` are from the queried token's perspective. Hence `buy_sell_ratio` computed from token-centric calls is only meaningful if the queried token is the pool's base token. For wSOL/USDC-style quote tokens, flip or skip. Verified for one pool only.
2. **wSOL on-chain data is polluted.** wSOL's "top pool" is a one-day-old MONERO/SOL pool with $2.31B `reserve_in_usd`. wSOL `total_reserve_in_usd` is 1.6e10 and `market_cap_usd` equals `fdv_usd` of 1.0e9. Do not apply on-chain indicators to SOL/wSOL; use CoinGecko market data for SOL.
3. On-chain 24h volume is far below CoinGecko aggregate for listed tokens (JUP 3.5M on-chain vs 42.7M aggregate; BONK 8.3M vs 23.5M). This validates the plan's rule never to mix sources in one ratio.
4. Token OHLCV is **top pool only** and its candle 0 is the partial current day; the token `volume_usd.h24` is an all-pool aggregate. For the unlisted baseline (indicator 1) compare like with like: either use pool-level h24 against the same pool's candles, or take the 24h figure from the top-pool candle sums. See the "Corrected endpoint map" row.
5. `market_chart` daily values are rolling-24h samples, the last point is "now", not a partial calendar day; see Q6 for the drop rule.
6. `/coins/{id}` default response is ~99 KB; the trimming params cut it to ~30 KB.
7. `tokens/multi` silently drops unknown addresses (200 with fewer rows). The batch must therefore be diffed against the request.
8. Rate limiting is a fixed per-minute window resetting at `:00`, returns a non-JSON body, and exposes no headers on 200s.
9. Plan gating: no 401/403 encountered anywhere. Only required-param error seen: `market_chart` and `coins/markets` need `vs_currency` (422 body `{"error":"Missing parameter vs_currency"}`).

## Corrected endpoint map

Only the rows that changed carry a "Change" note; the rest are confirmed as written in the plan.

| Use | Endpoint | Fresh TTL | Max stale | Change |
|---|---|---|---|---|
| Registry mint to id | `/coins/list?include_platform=true` (3.85 MB, 7,029 Solana mints) | 24 h | 7 d | confirmed; special-case native `solana` (no mint) and wSOL to `wrapped-solana` |
| Core market rows | `/coins/markets?vs_currency=usd&category=solana-ecosystem&per_page=100&price_change_percentage=24h,7d` | worker 5 min | 30 min | confirmed (100 rows) |
| Watch market rows | `/coins/markets?vs_currency=usd&ids=<=50>` | worker 30 min | 90 min | confirmed (50 of 50) |
| On-chain liquidity + top pools | `/onchain/networks/solana/tokens/multi/{<=50 addrs}?include=top_pools` | 10 min / 30 min | 30 / 90 min | **limit confirmed 50 (51 gives 400)**; 1 top pool per token in `included[]`; unknown addrs silently omitted; buy/sell perspective caveat |
| Baseline, listed | `/coins/{id}/market_chart?vs_currency=usd&days=8&interval=daily` to `total_volumes` | daily | 48 h | drop the final live point; 7 prior values = last 7 midnight points |
| Baseline, unlisted | `/onchain/networks/solana/tokens/{mint}/ohlcv/day?limit=8` (available on Analyst), candle idx 5 | daily | 48 h | **top-pool-only volume, newest first, idx 0 partial**: baseline must be compared with the same pool's volume, not token aggregate |
| Coin detail | `/coins/{id}?localization=false&tickers=false&community_data=false&developer_data=false` | 5 min | 24 h | trimming params mandatory |
| History chart | `/coins/{id}/market_chart?vs_currency=usd&days=1\|7\|30\|90\|365` | 5-30 min | 1d: 30 min; >=7d: 6 h | `vs_currency` required; spacing 5 min / 1 h / 1 h / 1 h / 1 d; no `interval` param |
| Trending pools | `/onchain/networks/solana/trending_pools` | 2 min | 15 min | confirmed (20 pools); response cached 30 s by CDN |
| Token on demand | `.../tokens/{mint}`, `.../info`, `.../pools` | 60 s / 1 h / 60 s | 2 h / 7 d / 2 h | confirmed; `/pools` returns 20. Max stale raised from 15 min to 2 h on 3 Dec so token pages show flagged stale values instead of gaps |
| Pool | `.../pools/{addr}`, `.../ohlcv/hour?aggregate=1&limit=100&currency=usd` | 60 s / 5 min | 2 h / 1 h | confirmed. Pool max stale raised from 15 min to 2 h on 3 Dec |
| Trades (Should) | `.../tokens/{mint}/trades` (also `.../pools/{addr}/trades`) | 30 s | 5 min | available; 180-310 KB per call, `meta.next_cursor` pagination |
| Search | `/search?query=`, `/onchain/search/pools?query=&network=solana` | 5 min | 1 h | confirmed |
| Health | `/ping` | | | confirmed |

## Recomputed scheduled budget

Multi-batch size is 50, so the core set (100 mints) needs 2 on-chain calls per refresh, as the plan assumed. Watch set (<=50) needs 1 markets call and 1 on-chain call per refresh. Month = 30 days.

| Job | Calls/month |
|---|---|
| core markets (1 per 5 min: 288/day) | 8,640 |
| core on-chain (2 per 10 min: 288/day) | 8,640 |
| watch markets + on-chain (2 per 30 min: 96/day) | 2,880 |
| baselines (<=150 per day) | 4,500 |
| registry (1 per day) | 30 |
| **Total** | **24,690 (about 24.7k)** |

Fits the 30k scheduled cap with about 5.3k headroom (17.7%). The 500-calls-per-minute limit is a fixed window; scheduled jobs peak at a handful of calls per minute, so burst limits only matter for interactive traffic and for the baseline batch (150 calls: spread it, or at least pace under ~100 per minute).
