# Methodology (v1.1)

`METHODOLOGY_VERSION = "1.1"`. The same text is rendered on `/methodology`. These indicators are
**analysis** of public market data. They are not safety ratings, predictions or investment advice.
Nothing on this site is financial advice.

## Single-source rule

Every volume comparison uses **one source for both sides**. The source is stored with each
baseline and returned on each indicator (`Metric.source`), and the UI shows it.

| Token | 24h volume | Daily history | `source` |
|---|---|---|---|
| Listed on CoinGecko (has a CoinGecko id) | CoinGecko aggregate `total_volume`, all markets | CoinGecko `market_chart` daily volumes | `coingecko_aggregate` |
| Unlisted (on-chain only) | the **pinned top pool's** `volume_usd.h24` | that same pool's daily candles | `onchain_top_pool` |

Token-level on-chain volume (all pools) is never compared with single-pool candles, and CoinGecko
aggregate volume is never divided by DEX liquidity. On-chain volume is far below the aggregate
(JUP: $3.5M on-chain against $42.7M aggregate), so a value is never compared across sources.

## Indicators

### volume_vs_median
`vol_24h / median(last 7 complete UTC days) - 1`. A value of `1.0` means today is double the typical
day (shown as "+100% vs 7-day median").

Null reasons: `insufficient_history` (fewer than 3 complete days), `zero_baseline` (median is 0),
`baseline_too_low` (the median is below the `$10,000` floor, `VOLUME_MEDIAN_FLOOR_USD`: a ratio over a
near-zero baseline is meaningless, e.g. a $5 median gave "+281,404%"; checked after
`insufficient_history`),
`baseline_stale` (the newest complete day is older than today minus 2 days),
`top_pool_changed` (unlisted tokens only: the pool the history was built from is no longer the
top pool, so the baseline restarts), `data_unavailable` (no current 24h volume).

### dex_volume_to_liquidity
Token-level on-chain 24h volume divided by token-level on-chain liquidity (`total_reserve_in_usd`),
both across all pools. Null reason: `no_liquidity` (zero or missing liquidity).

### top_pool_share
`max(pool reserves) / sum(pool reserves)` over the token's pools (`tokens/{mint}/pools`, up to 20).
Null reason: `no_pools`.

**One pool set.** The token page's liquidity summary (`TokenDetail.liquidity`: total liquidity, top
pool, top pool share), `top_pool_share` and `buy_sell_ratio` are all derived from that same pools
list, so the numbers on a page never disagree. The summary's total is the sum of those pools'
reserves, not the token-level `total_reserve_in_usd` (which `dex_volume_to_liquidity` keeps using, by
definition, with the token-level volume). Research reports use the same values.

### buy_sell_ratio
24h buys divided by 24h sells, summed over the token's pools, from the token's side of each trade.
Null reason: `no_sells`.

`top_pool_share` and `buy_sell_ratio` need the pools list, so they exist on token pages and reports
only. List views carry `volume_vs_median` and `dex_volume_to_liquidity`.

## Day attribution (complete UTC days only)

- **CoinGecko `market_chart?days=8&interval=daily`.** `total_volumes` points sit at 00:00 UTC, plus a
  final live "now" point. Any point not exactly at midnight is dropped. A midnight point at day D is
  the rolling 24h volume ending at D 00:00, so it is attributed to **day D-1**. The last 7 complete
  days are kept.
- **GeckoTerminal pool `ohlcv/day`.** `ohlcv_list` is newest first, `[ts_s, o, h, l, c, volume]`.
  The current partial day (index 0) is dropped (candles dated today or later are never used). A
  candle's timestamp is the day start, so its day is `date(ts)`. Volume is index 5.
- Baselines are rebuilt daily at 00:30 UTC (and on worker startup when the table is empty) for the
  core and watch tokens, keeping the newest 8 days per token and source. Untracked tokens compute
  the baseline on demand from the same endpoints, cached for 24 hours, and nothing is stored.
- If an unlisted token's top pool changes, its stored on-chain history is deleted and rebuilt from
  the new pool.

## SOL base asset

On-chain indicators are **not computed for SOL / wSOL** (`So11111111111111111111111111111111111111112`).
SOL is the quote side of most pools, and its on-chain top pool and reserves are polluted by spam pools.
`dex_volume_to_liquidity`, `top_pool_share` and `buy_sell_ratio` return
`not_meaningful_for_base_asset`. `volume_vs_median` is still computed from the CoinGecko aggregate.

## Thresholds

| Name | Value |
|---|---|
| Unusual volume | `volume_vs_median >= 1.0` **and** 24h volume `>= $100,000` |
| Overview "Unusual volume" list | top 10 tracked tokens flagged, largest value first |
| Gainers / losers floor | on-chain liquidity `>= $50,000` |
| Minimum history | 3 complete days (median uses up to 7) |
| Volume baseline floor | 7-day median of at least $10,000 (`baseline_too_low` below it) |
| Stale baseline | newest complete day older than today minus 2 days |

## Data and freshness

Market data: CoinGecko. On-chain pool data: GeckoTerminal (CoinGecko API). Values carry `as_of`
and `stale`. Data older than its endpoint's maximum stale age is not served as a value. A missing
input gives `value: null` with a reason code, never `NaN`, `Infinity` or an error.

## Research reports

`POST /api/v1/reports/token/{mint}` collects one bundle (token detail with indicators, a 30-day
chart, up to 10 pools by reserve) through the same services and cache as the token page, builds the
report with a pure function (no I/O, no clock) and stores it immutably. Statements are templated
sentences, never generated text. A **fact** states numbers only. An **analysis** statement interprets
neutrally and references at least one value that a fact in the same report also states. Every
`refs` entry is a key of the payload's `values`. `data_as_of` is the oldest component's time.

## Changelog

- 1.1: volume vs median requires a 7-day median of at least $10k.
- 1.0: first release.
