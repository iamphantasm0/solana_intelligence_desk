# Methodology (v1.3)

`METHODOLOGY_VERSION = "1.3"`. The same text is rendered on `/methodology`. These indicators are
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

- **Population**: tracked rows with market data, minus stable-value tokens unless
  `?stablecoins=include` (default `exclude`). The response states the counts
  (`population.stablecoins_excluded`, `population.label`, e.g. "62 tracked tokens besides SOL, 26
  stable-value tokens excluded"). The subline does not repeat the population.
- **Movers**: the population's tokens other than SOL that have a 24h change. The headline, breadth,
  the SOL comparison and the gain/loss cards all count movers, so they always quote the same total.
- Volume share, unusual activity and liquidity use the population, each limited to the tokens that
  have that input. SOL is excluded from every tile's token count; its volume still counts in the
  volume-share figure, which names it ("across SOL and N other tokens").

### Stablecoins and other stable-value tokens

Stable-value tokens hold a steady price, so they would pull every count toward zero. Kinds
(`stablecoin` on unusual rows): `dollar`, `yield`, `value`.

- `stablecoins` category → `tokens.is_stablecoin` (`dollar`).
- `yield-bearing-stablecoins` → `tokens.is_yield_stable` (`yield`; wins when both apply).
- `tokenized-treasuries`, `tokenized-t-bills`, `tokenized-money-market-fund-mmfs`,
  `tokenized-credit`, `tokenized-private-credit` → `tokens.is_stable_value` (`value`; a token in any
  of them). Broader real-world-asset, tokenized-stock and gold categories are not used: those prices
  move.

The daily registry job reads each category from `/coins/markets?category=…` (250 coins a page, at
most 2 pages each, scheduled priority, about 7 calls a day) for the core and watch tokens. A token
not found gets `false` only when the category (every one, for `is_stable_value`) was read to its
last page; otherwise it stays `null`.

**Low-volatility rule (any price, flags `null` or `false`)**: |24h change| ≤ 0.5% and |7d change|
≤ 1.5%, both reported (`LOWVOL_24H_PCT`, `LOWVOL_7D_PCT`): kind `value`. It catches tokenized funds
CoinGecko has not categorised (USYC, BUIDL, USTB, JAAA, OUSG and similar at $1 to $110).

**Price fallback (only when all three flags are `null`)**: price between $0.95 and $1.50, |7d
change| ≤ 1% and |24h change| ≤ 2% (a missing 24h change counts as 0). Up to $1.05 `dollar`, above
that `yield`. SOL is never a stable-value token.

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

Subline (fact): "Median move −3.6%. 9 tokens traded at least twice their usual daily volume." The
median is over the movers. The unusual count uses the unusual-activity rule below; when stable-value
tokens are included it adds ", two of them stable-value tokens". In a market-wide surge the second
sentence is the surge sentence (below).

### At a glance (four tiles, all analysis)

**Breadth.** Up (> +0.5%), flat and down (< −0.5%) counts of the movers. State: ≥ 70% down "Broad
decline", ≥ 70% up "Broad rally", ≥ 55% down "Most tokens fell", ≥ 55% up "Most tokens rose",
otherwise "Mixed day". Figure: the larger of the down and up counts ("52 of 62", "fell more than
0.5%"). Comparison: "Median move −3.6%, against SOL at −8.4%."

**Concentration.** Population tokens with 24h volume (CoinGecko, all markets) above zero, largest
first. Top-five share ≥ 60% "Trading concentrated", ≥ 40% "Trading fairly concentrated", otherwise
"Trading spread out". Comparison: "SOL alone took 58%; the next four took 24%, and the remaining 57
tokens shared 18%." The three whole percentages add up to 100 (the lead, the top five minus the
lead, the rest). "alone" only when the leader's share is at least 40% (`ALONE_SHARE`); otherwise
"PUMP took the largest share, 13%; …". With five tokens or fewer: "…; the remaining 2 tokens took
8%."

**Unusual activity.** A token is unusual when `volume_vs_median ≥ 1.0` (24h volume at least twice
its 7-day median day) and its 24h volume is at least $100,000, the same rule as the overview list.
It is a **thin market** only when its on-chain liquidity is known and under $250,000; a missing
figure gets no flag, and SOL never does. State: none "Volume near normal everywhere", otherwise "N
tokens trading far above normal". The base is the tokens that have a `volume_vs_median` value; with
no base (no volume history yet) the tile is null. The caveat appears only when a flagged token is
thin.

**Market-wide surge** (`market_wide`): at least 3 tokens unusual (`SURGE_MIN_TOKENS`) and either at
least 40% of the base (`SURGE_SHARE`) or SOL itself unusual. Then the state is "Volume surged across
the market" and the comparison "STRK leads at 15.9×, against SOL at 2.9×." The reference multiple
(`reference_multiple`) is SOL's, else the base's median; a **standout** (`standout` on rows) is a
non-SOL token at least twice it (`STANDOUT_FACTOR`).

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

- **Unusual activity**: in a surge, first "Volume surged across the market: 31 of 57 tokens traded
  at least twice their usual volume, SOL included (2.9×)." (or "; SOL was at 1.2×."), then the
  standouts "Standing out even so, at least twice SOL's multiple: STRK (15.9×), PSOL (13.0×) and
  PRIME (10.2×), and 4 more." (or "No token stood far above the rest."). Otherwise "N tokens traded
  at least twice their usual volume." Then "Two of them have under $250K of on-chain liquidity, so a
  few large trades can move them." or "None of them has under $250K of on-chain liquidity." Rows
  carry `thin_market`, `standout` and the stable kind.
- **Where the money trades**: "SOL alone took 58% of 24h volume across the 62 tokens with reported
  volume, and the top five took 82%." (below 40%: "PUMP took the largest share of 24h volume, 13%,
  across …"). Rows carry `volume_share` (top 10).
- **Trending pools**: a pool is **new** when it was created at most 7 days before the data time, and
  a **thin pool** when its 24h volume is at least 20× its reserves. "Two of the 10 opened in the last
  7 days, and one traded at least 20× its own liquidity. {pool} traded the most."

### Card takeaways

| Card | Kind | Rule |
|---|---|---|
| SOL price, 7 days | analysis | if \|SOL 24h\| < 2%: "SOL is down 3.1% over 7 days."; else the week before today, `((1 + 7d) / (1 + 24h) − 1)`: "SOL was up 3.3% on the week before today's drop." |
| SOL 24h volume | analysis | "Volume is 1.4× a usual day: busier than usual as the price fell." Bands on `volume_vs_median`: ≥ 1.0 far busier, ≥ 0.25 busier, > −0.25 about normal, else quieter. "as the price fell/rose" only when busier and \|24h\| ≥ 2%. |
| 24h change | analysis | median mover: "Without the 26 stable-value tokens near 0%, the median token moved −3.6%." / "Including stable-value tokens, …" |
| Unusual volume | analysis | in a surge "Volume surged across the market; STRK leads at 15.9×, against SOL at 2.9×."; else the count of stable-value tokens among the unusual (when included), else the leading multiple |
| Biggest gain / loss | fact | movers above +5% / below −10%: "3 of 62 tracked tokens gained more than 5% today." |
| Trending pools volume | fact | "Two of the 10 trending pools opened in the last 7 days." |
| Buys against sells | fact | summed buys ÷ sells over the trending pools: ≥ 1.1 "Buys outnumbered sells", ≤ 0.91 "Sells outnumbered buys", else "about even"; plus "buys led in N of M pools". No card when there were no sells. |
| DEX liquidity | fact | from 40%: "{token} alone holds 45% of the DEX liquidity of tracked tokens."; below: "PUMP holds the largest share, 13%, of …" |

### Token page: the read

Up to four sentences on `GET /api/v1/tokens/{mint}` (`read`). SOL's changes come from the same
tracked snapshot as the overview.

1. **Price vs SOL** (fact): "JUP is down 9.6% today and up 2.1% over 7 days: 1.2 points behind SOL
   today (−8.4%) but 3.0 points ahead of it over the week (−0.9%)." A difference under 1 point reads
   "in line with SOL". When both periods share a relation it is said once: "in line with SOL both
   today (−8.6%) and over the week (−8.1%)", "1.2 points behind SOL today (−8.4%) and 3.0 points
   behind over the week (−0.9%)". No comparison on SOL's own page or when the snapshot is
   unavailable.
2. **Volume vs usual** (analysis): "Trading volume is 0.8× its median day: about normal, even with an
   8.4% price move." (the bands above; the price clause when \|24h\| ≥ 5% and the value is below
   0.25). "a"/"an" follows the number as spoken: an 8, an 11, an 18, an 80–89, an 800–899.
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

**Context** (`context`): rank lines among the tracked tokens other than stable-value ones (SOL always
counted), the token itself
counted with its page value: "Fell more than 55 of 62 other tracked tokens" (or "Rose more than …"),
"9th largest of 66 tracked tokens", "4th most traded …", "6th by DEX volume …". When the token is not
in the tracked core set, the lines are null. `context` also carries the comparison values the read
uses (`sol_change_24h_pct`, `top_pool_volume_share`, `dex_volume_share`).

### Reports

Reports built from methodology 1.2 (`schema_version: 2`) start with a **Summary** section: the
token's read at build time. Its comparison values are stored in the payload's `values`. Earlier
reports are never rewritten and keep their original sections.

Report sentences use the page's wording: volume as "24h volume is 1.1× its median day of the last 7
days", then "Trading volume is about normal." (the bands above); DEX names for display (Raydium,
Raydium CLMM, Orca, Meteora, Meteora DLMM, PumpSwap; other ids title-cased) in the sentences and
the pools table; the true minus sign "−"; and the top pool's share "of on-chain liquidity", as in
the Summary.

## Wallet tags

Tags describe what a wallet's recent trades show. They do not say who the wallet is, and they are
not a score, a rating or a prediction. Each tag is **analysis** of CoinGecko wallet trades, is
deterministic (same trades, same tags) and carries the transaction hashes it rests on (at most 10,
most recent first) plus the number of supporting trades, which can be larger. A wallet can carry
several tags at once. Thresholds live in `backend/app/insights/rules.py`.

All tags use the wallet's trades from the last 7 days. Trades are in USD at the time of the trade.

| Tag | Rule | Threshold |
| --- | --- | --- |
| `accumulator` | Net USD bought minus sold for one token is positive and large, with several buys | net >= +$1,000 (`NET_FLOW_MIN_USD`) and at least 2 buys |
| `distributor` | Net USD sold minus bought for one token is large, with several sells | net <= -$1,000 and at least 2 sells |
| `frequent_trader` | Many trades in the window | at least 50 trades (`FREQUENT_TRADES_7D`) |
| `large_trader` | The typical trade is large | median trade >= $10,000 (`LARGE_TRADE_MEDIAN_USD`) |
| `early_entrant` | The wallet's first buy of a token came soon after the token's top pool was created | first buy within 24 h of the pool's `created_at` (`EARLY_ENTRANT_HOURS`) |

`accumulator`, `distributor` and `early_entrant` are per token (the tag names the token);
`frequent_trader` and `large_trader` are about the wallet as a whole.

**Coverage.** CoinGecko returns a wallet's trades for the last 7 days by default (30 days at most)
and only the first page of 100 rows. The tags only describe what was seen. `early_entrant` is
evaluated only when the token's top pool was created inside the observed window, because only then
can the wallet's first buy be seen. The window starts at `now - 7 days`; when the page is full
(100 rows, so older trades were cut off) it starts at the earliest trade seen instead, whichever is
later. Outside that window there is no coverage and no tag is given, which is not the same as the
wallet not being early. The pool's creation time is the top pool's, which can change.

**CoinGecko PnL is not used for tags.** Profit and loss figures are not an input to any tag, and
no tag says a wallet made or lost money.

**Implausible PnL is hidden.** CoinGecko's PnL totals are shown as given, except when a total's size exceeds $1 billion
(`PNL_PLAUSIBLE_MAX_USD`). That happens for program, vault and pooled addresses, so SID hides the PnL for that address and says
why. A single token's figures above the same limit are dropped from the table.

Each tag a profile page shows is also stored as an append-only observation
(`wallet.tag.<name>`) with the methodology version in force; earlier observations and reports are
never rewritten.

## Watchlist alerts

"Recent changes" on the watchlist page lists alerts for tokens a signed-in wallet has starred. An
alert is a stored fact about a change, not a signal. Alerts use only data the scheduled jobs already
stored, so they make no CoinGecko calls of their own.

Alerts cover tokens SID refreshes on a schedule: the tracked set and the most-watched tokens (the 10
most-starred tokens outside the tracked set, across all users). A starred token outside that group is
not evaluated. A newly added token needs at least 3 complete days of volume history before the volume
rule can apply, and about a day of liquidity history (a snapshot 20 to 28 hours old) before the
liquidity rule can. The feed's empty state says so. There are two rules:

| Alert | Rule | Threshold |
| --- | --- | --- |
| `alert.volume_surge` | 24h volume is at least twice the usual day (`volume_vs_median` of 1.0 or more, as defined above) | 2× the 7-day median day |
| `alert.liquidity_drop` | Total pool liquidity CoinGecko reports is down compared with the snapshot nearest 24 hours ago | 20% or more; only snapshots 20 to 28 hours old count, and with none there is no claim |

Each alert is written as an append-only observation. The same alert kind for the same token is not
written again within 6 hours (dedup window). The alert sentence states numbers only ("Trading volume
reached 2.4× its usual daily level"). It carries no verdict and no advice.

## Seen trading alongside (co-trading)

A wallet profile can list other wallets that traded the same tokens at nearly the same time. Two
wallets are paired when, within the last 30 days of trades SID has stored, they traded the same
token within 10 minutes of each other (plus or minus, inclusive) on **3 or more different tokens**.
The list shows the top 10 pairs, ordered by number of shared tokens, then paired trades.

**Co-timing is not common ownership.** Wallets can trade together because they react to the same news,
use the same venue or follow the same signal. The list says nothing about who controls a wallet or
whether wallets are linked. It only covers trades SID has already stored, so a wallet with few stored
trades shows few pairs. The profile page shows this caveat and a coverage note.

## Exit cost (market depth)

"What would selling it return?" on a token page asks one question: how much would a sale of a given
size return now, and what would it cost, all in (its exit cost). It is research on a market, not a trading tool. There is no wallet input, no swap and no
transaction. The standard sizes are $100, $1,000, $10,000 and $50,000, and a custom size between $10
and $1,000,000.

- **Pool model.** For the largest pool on a constant-product DEX (Raydium and PumpSwap) SID computes
  the sale with `x * y = k`. The fee comes off the input first. The fee is the pool's own fee when
  CoinGecko reports one, else a documented default (Raydium 0.25%) or a third-party estimate
  (PumpSwap 0.30%). Other DEXes (for example Orca, Meteora and Raydium CLMM) are shown as unsupported
  for this model ("Pool type not modelled") rather than guessed.
- **Jupiter route.** Jupiter is asked for a price quote only, for the same sizes against USDC. The
  quote is labelled "Quote by Jupiter" and is an estimate, not a guaranteed fill. It can differ from
  the pool model because Jupiter may route through several venues.
- **Headline figures.** The cards at the top of the panel ($1K and $10K) lead with the pool model on
  CoinGecko reserves, with Jupiter's quote beside it as a cross-check. Where the pool type is not
  modelled or has no reserve data, Jupiter's quote stands in and the card says why.
- **Exit cost (all-in cost).** The cost is the shortfall of what the sale returns against its value
  at the token's CoinGecko price before the sale. It includes curve slippage, fees and any gap
  between the pool's price and CoinGecko's. The pool model and Jupiter's quote use this same basis,
  so "returns about" always equals the size less the exit cost. (Jupiter is asked for an amount
  rounded to 3 significant digits so quotes can be cached; its result is scaled back to the exact
  size.) It is a number, not a rating: the page gives no verdict such as "safe" or "risky" and no
  advice.

When a part has no number (no route found, pool type not modelled, quote unavailable), the page
shows a status instead of a figure. Each part fails on its own.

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

- 1.3: wallet behaviour tags (accumulator, distributor, frequent_trader, large_trader,
  early_entrant) from a wallet's 7-day trades; observations record the methodology version.
- 1.2: plain-language insight sentences on the overview and token pages; stablecoins and other
  stable-value tokens from CoinGecko categories and a low-volatility rule; reports start with a
  Summary section.
- 1.1: volume vs median requires a 7-day median of at least $10k.
- 1.0: first release.
