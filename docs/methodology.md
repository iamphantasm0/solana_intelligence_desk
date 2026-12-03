# Methodology (v1.2)

`METHODOLOGY_VERSION = "1.2"`. The same text is rendered on `/methodology`. These indicators are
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

## Insight sentences

The overview and token pages show what the numbers mean, not only the numbers. Every sentence is
produced by a fixed rule in `backend/app/insights/` (no generated text). All thresholds are named
constants in `app/insights/rules.py`. A sentence whose inputs are missing is left out; nothing is
guessed. Facts (`kind: "fact"`) state numbers; analysis (`kind: "analysis"`) interprets them in
neutral words. No sentence uses advice words (buy or sell as a call to act, invest, recommend, safe,
risky, opportunity, should); a test checks every sentence against that list.

Formatting: percentages of change have one decimal (`−8.4%`, `+2.0%`); shares are whole percent;
multiples have one decimal (`2.5×`); numbers under ten are written as words where a sentence starts
with them ("Two of the 10 ...").

### One snapshot, one population

Every overview insight is computed from **one snapshot** of the tracked core rows (`tracked:core`),
SOL's own row included, so SOL's change is the same in every sentence. The insights section is null
(`reason: "data_unavailable"`) when the market part of that snapshot is too old to serve.

- **Population**: tracked rows with market data, minus stablecoins unless `?stablecoins=include`
  (default `exclude`). The response states the counts (`population.stablecoins_excluded`,
  `population.label`, e.g. "62 tracked tokens besides SOL, 11 stablecoins excluded").
- **Movers**: the population's tokens other than SOL that have a 24h change. The headline, breadth,
  the SOL comparison and the gain/loss cards all count movers, so they always quote the same total.
- Volume share, unusual activity and liquidity use the whole population (SOL included), each limited
  to the tokens that have that input.

### Stablecoins

A token is a stablecoin when CoinGecko lists it in the `stablecoins` category; a yield-bearing
dollar token when it is in `yield-bearing-stablecoins` (that flag wins when both apply). The daily
registry job reads both categories from `/coins/markets?category=…` (250 coins a page, at most 2
pages each, scheduled priority, so a few calls a day) and stores `tokens.is_stablecoin` and
`tokens.is_yield_stable` for the core and watch tokens. A token not found gets `false` only when
the category was read to its last page; otherwise it stays `null`.

**Fallback (only when both flags are `null`)**: price between $0.95 and $1.50, |7d change| ≤ 1% and
|24h change| ≤ 2% (a missing 24h change counts as 0). Up to $1.05 it is a dollar stablecoin, above
that a yield-bearing dollar token. Euro, franc and gold tokens are not caught by this rule.

### Overview headline and subline

Day: SOL's 24h change below −0.5% is a down day, above +0.5% an up day, otherwise flat
(`SOL_FLAT_PCT = 0.5`). A token "fell" when its 24h change is below −0.5% and "rose" when above
+0.5% (`FLAT_PCT`), the same rule as breadth.

| Case | Sentence |
|---|---|
| Down day, at least half the movers fell | "SOL is down 8.4% today, and 52 of 62 tracked tokens fell with it." |
| Down day, fewer than half fell | "SOL is down 8.4% today, but only 20 of 62 tracked tokens fell." |
| Up day | the same with "up" and "rose" |
| Flat day | "SOL is little changed today (+0.2%). 30 of 62 tracked tokens rose more than 0.5% and 20 fell more than 0.5%." |

Subline (fact): "Median move −3.6% across {population}. 9 tokens traded at least twice their usual
daily volume." The median is over the movers. The unusual count uses the unusual-activity rule
below; when stablecoins are included it adds ", two of them yield-bearing dollar tokens".

### At a glance (four tiles, all analysis)

**Breadth.** Up (> +0.5%), flat and down (< −0.5%) counts of the movers. State: ≥ 70% down "Broad
decline", ≥ 70% up "Broad rally", ≥ 55% down "Most tokens fell", ≥ 55% up "Most tokens rose",
otherwise "Mixed day". Figure: the larger of the down and up counts ("52 of 62", "fell more than
0.5%"). Comparison: "Median move −3.6%, against SOL at −8.4%."

**Concentration.** Population tokens with 24h volume (CoinGecko, all markets) above zero, largest
first. Top-five share ≥ 60% "Trading concentrated", ≥ 40% "Trading fairly concentrated", otherwise
"Trading spread out". Comparison: "SOL alone took 45%. The other 58 tokens shared 31%."

**Unusual activity.** A token is unusual when `volume_vs_median ≥ 1.0` (24h volume at least twice
its 7-day median day) and its 24h volume is at least $100,000, the same rule as the overview list.
It is a **thin market** when its on-chain liquidity is under $250,000 or missing. State: none "Volume
near normal everywhere", otherwise "N tokens trading far above normal". The base is the tokens that
have a `volume_vs_median` value; with no base (no volume history yet) the tile is null.

**Liquidity depth.** Population tokens with on-chain liquidity above zero. Deep means more than
$1,000,000. If fewer than half are deep: "Liquidity thin outside the top N" ("Liquidity thin across
all tokens" when none is deep); otherwise "Liquidity deep across most tokens". Figure: the median
liquidity.

### Did tokens follow SOL?

For each mover, `rel = change − SOL's change` (rounded to 9 decimals, so 2.0 is exactly 2.0).
`|rel| ≤ 2.0` points: moved with SOL; above +2.0: the "above" group; below −2.0: the "below" group.
Lead: ≥ 60% with SOL "Mostly, yes.", ≥ 30% "Partly.", otherwise "Mostly not."

| Day | Below group | Above group | Answer ending |
|---|---|---|---|
| Down | Fell further than SOL | Held up better than SOL | "… 9 held up better and 12 fell further." |
| Up | Lagged SOL | Rose more than SOL | "… 9 rose more than SOL and 12 lagged it." |
| Flat | Underperformed SOL | Outperformed SOL | "… 9 outperformed SOL and 12 underperformed it." |

### Section answers

- **Unusual activity**: "N tokens traded at least twice their usual volume." plus "Two of them have
  under $250K of on-chain liquidity, so a few large trades can move them." or "All have at least
  $250K of on-chain liquidity." Rows carry `thin_market` and the stablecoin kind.
- **Where the money trades**: "SOL alone took 45% of 24h volume across 62 tracked tokens, and the
  top five took 69%." Rows carry `volume_share` (top 10).
- **Trending pools**: a pool is **new** when it was created at most 7 days before the data time, and
  a **thin pool** when its 24h volume is at least 20× its reserves. "Two of the 10 opened in the last
  7 days, and one traded at least 20× its own liquidity. {pool} traded the most."

### Card takeaways

| Card | Kind | Rule |
|---|---|---|
| SOL price, 7 days | analysis | if \|SOL 24h\| < 2%: "SOL is down 3.1% over 7 days."; else the week before today, `((1 + 7d) / (1 + 24h) − 1)`: "SOL was up 3.3% on the week before today's drop." |
| SOL 24h volume | analysis | "Volume is 1.4× a usual day: busier than usual as the price fell." Bands on `volume_vs_median`: ≥ 1.0 far busier, ≥ 0.25 busier, > −0.25 about normal, else quieter. "as the price fell/rose" only when busier and \|24h\| ≥ 2%. |
| 24h change | analysis | median mover: "Without the 11 stablecoins near 0%, the median token moved −3.6%." / "Including stablecoins, …" |
| Unusual volume | analysis | count of yield-bearing dollar tokens among the unusual (when included), else the leading multiple |
| Biggest gain / loss | fact | movers above +5% / below −10%: "3 of 62 tracked tokens gained more than 5% today." |
| Trending pools volume | fact | "Two of the 10 trending pools opened in the last 7 days." |
| Buys against sells | fact | summed buys ÷ sells over the trending pools: ≥ 1.1 "Buys outnumbered sells", ≤ 0.91 "Sells outnumbered buys", else "about even"; plus "buys led in N of M pools". No card when there were no sells. |
| DEX liquidity | fact | "{token} alone holds 40% of the DEX liquidity of tracked tokens." |

### Token page: the read

Up to four sentences on `GET /api/v1/tokens/{mint}` (`read`). SOL's changes come from the same
tracked snapshot as the overview.

1. **Price vs SOL** (fact): "JUP is down 9.6% today and up 2.1% over 7 days: 1.2 points behind SOL
   (−8.4%) today, 3.0 points ahead of it (−0.9%) over the week." A difference under 1 point reads
   "in line with SOL". No comparison on SOL's own page or when the snapshot is unavailable.
2. **Volume vs usual** (analysis): "Trading volume is 0.8× its median day: about normal, even with a
   9.6% price move." (the bands above; the price clause when \|24h\| ≥ 5% and the value is below
   0.25).
3. **Top pool** (analysis): the top pool's share of the pools' reserves against its share of their
   24h volume. Volume share more than 10 points below: "… but it handled only 30% of DEX volume, so
   trading is spread across pools"; more than 10 points above: "… so most trading runs through it";
   otherwise "and a similar 55% of DEX volume". A single pool: "All on-chain liquidity and DEX volume
   sit in one pool, …".
4. **DEX share** (analysis): Solana DEX volume (all pools) ÷ CoinGecko all-market volume. Under 25%
   "Only 9% …; the rest traded on other markets CoinGecko tracks", under 60% "About …", otherwise
   "Most …". Above 100% the sentence says the two sources do not line up.

Sentences 3 and 4 are not produced for SOL (base asset). An on-chain-only token has no price or DEX
share sentence.

**Context** (`context`): rank lines among the non-stablecoin tracked tokens, the token itself
counted with its page value: "Fell more than 55 of 62 other tracked tokens" (or "Rose more than …"),
"9th largest of 66 tracked tokens", "4th most traded …", "6th by DEX volume …". When the token is not
in the tracked core set, the lines are null. `context` also carries the comparison values the read
uses (`sol_change_24h_pct`, `top_pool_volume_share`, `dex_volume_share`).

### Reports

Reports built from methodology 1.2 (`schema_version: 2`) start with a **Summary** section: the
token's read at build time. Its comparison values are stored in the payload's `values`. Earlier
reports are never rewritten and keep their original sections.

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

- 1.2: plain-language insight sentences on the overview and token pages; stablecoins from
  CoinGecko categories; reports start with a Summary section.
- 1.1: volume vs median requires a 7-day median of at least $10k.
- 1.0: first release.
