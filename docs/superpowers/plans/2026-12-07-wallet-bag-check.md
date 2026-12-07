# Wallet Exit Check ("Bag check", single wallet) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** On `/wallet/[address]`, show what the wallet's largest Solana token holdings would return if each were sold in one go. It shows the paper value, the return and the exit cost, with evidence. It is not a trading tool.

**Data rule (rev 2, 7 Dec): CoinGecko first.** Every headline number comes from CoinGecko data plus SID's own maths: the holdings, the prices, and the return from SID's constant-product pool model on CoinGecko reserves (the same model as the token page's exit-cost cards). Jupiter is an **optional cross-check** shown beside the model. It stands in, labelled with the reason, only where the pool type is not modelled or has no reserve data. The feature still works with no Jupiter key.

**Architecture:** A new read-only endpoint, `GET /api/v1/wallets/{address}/exit`, built from cached upstream reads:
1. CoinGecko `/onchain/wallets/{address}/pnl`, already called and cached for an hour by the profile page, gives the holdings estimate.
2. One CoinGecko `tokens/multi` call gives current prices.
3. For each of at most 5 holdings, CoinGecko pools (`fetch_token_pools`, usually cached) and `pool_composition` for the largest supported pool feed the pool model.
4. Optional: one Jupiter quote-only call per holding, run one after another through the existing pacer, as the cross-check.

The pool-model part of `services/depth.py` is pulled out into a reusable helper (Task 2b) so both views share one implementation. Two pure modules estimate holdings and write the sentences, and a service puts them together. The frontend panel loads client-side, like `LiquidityDepth`, after the profile.

**Tech Stack:** FastAPI, Pydantic v2, Redis `cached_fetch`, pytest with respx and fakeredis, Next.js App Router, TanStack Query, Vitest, Playwright.

**Spec:** The feature brief in this session, plus the competitor brief in `docs/agent-log/2026-12-07.md` ("optional single-wallet bag check"). Binding rules: `docs/superpowers/plans/2026-12-04-sid-intelligence-expansion.md` (Global Constraints), `docs/methodology.md` (Market depth) and `docs/capability-matrix.md` (row `/onchain/wallets/{addr}/pnl`).

---

## Data source decision (read this first)

**Finding: CoinGecko has no wallet-balance endpoint that SID can use, and the PnL response has no current-balance field.**

Evidence:
- `backend/tests/fixtures/coingecko/wallet_pnl_{0,1}.json`. Every `token_stats[]` row has exactly these keys: `address, name, symbol, decimals, network, realized_pnl_usd, unrealized_pnl_usd, average_buy_price_usd, average_sell_price_usd, total_buy_count, total_sell_count, total_buy_token_amount, total_sell_token_amount, total_buy_usd, total_sell_usd`. There is no `token_balance` and no `value_usd`. `docs/capability-matrix.md:32` lists the same fields.
- `token_balance` exists only on per-token endpoints (`top_traders`, `top_holders`, see `capability-matrix.md:28`). Those are indexed by token, not by wallet, so they cannot list a wallet's holdings.
- The only wallet endpoints in `backend/app/coingecko/client.py` are `wallet_trades` (7 days, at most 100 rows) and `wallet_pnl` (all time, every token; the fixture keeps 10 rows of 96 and 380).

**What CoinGecko's own numbers imply.** For rows where `unrealized_pnl_usd` is not null, CoinGecko treats the token as still held, and its figure matches `net × (price − average_buy_price_usd)` with `net = total_buy_token_amount − total_sell_token_amount`. Checked on the fixtures:
- wallet_1 SOL: net 14,641.29, unrealized −1,261,299 → implied price ≈ $66.9 (stored trades on 4 Dec show SOL at $68.0).
- wallet_0 hSOL: net 24.95, unrealized −1,782 → implied ≈ $78.7.
- Rows with `unrealized_pnl_usd: null` are closed, or net ≤ 0. Example: wallet_0 PYTH has 0 bought and 11 sold, because it came in by transfer.

**Proposed v1 source (decision D1 for the user):** estimate each holding as **swap net = bought − sold, from CoinGecko's PnL record**. Use only rows with a non-null `unrealized_pnl_usd` and a net above 0. Label it everywhere as an estimate from CoinGecko's swap history.

Limits we must state on the page:
- Tokens received by transfer, airdrop or CEX withdrawal are not counted.
- Tokens sent out by transfer still look held.
- Staking, LP and lending positions are not seen.

Alternatives, if the user rejects D1:
- (a) Use 7-day `wallet_trades` net flow. This is worse: it is 7 days only, at most 100 trades, and has the same transfer blindness.
- (b) Solana RPC `getTokenAccountsByOwner`. This is the accurate source, but RPC is ruled out.
- (c) Drop the feature.

D1 is the least-bad option. It costs no extra CoinGecko call for the holdings themselves, because `wallet_pnl` is already cached for an hour when the profile is open.

---

## Global Constraints

- Analysis, not advice. No swap, no signing, no transaction, no trade buttons.
- Never use "your position", "buy", "swap", "execute" or "trade now" in the panel. The `LiquidityDepth.test.tsx` regex `/your position|swap|trade now|buy|execute/i` is reused for the new panel.
- No safe or unsafe ratings and no numeric confidence scores. Every sentence is a `fact` (numbers only) or an `analysis` (interprets a number a fact states).
- Every generated sentence passes `ADVICE_RE` (`backend/app/reports/narrative.py`). Note that it rejects "sell it", "sell now", "to sell", "could sell" and "selling these/them". Use "sold in one go" or "selling each holding in one go".
- Never call a wallet a whale, insider, bot, sniper or manipulator.
- All CoinGecko calls go through `CoinGeckoClient` (`cached_fetch` + BudgetGuard), priority `interactive`, with stale fallback. Jupiter goes through `JupiterClient.quote` only (quote path, no `taker`). Keys stay server-side and are never logged.
- **CoinGecko first.** A row's headline (`exit_usd`, `cost_pct`, `source`) is the pool model whenever it has numbers. Jupiter is the headline only when the model has none (`unsupported_pool_model` or `no_reserves`), and the source label says why. Totals add up headline figures. With no Jupiter key, the panel still shows every modelled row.
- No RPC.
- `/wallets/{address}/exit` is charged per IP (`UPSTREAM_MISS`) and is **never** wrapped in `exempt_upstream_misses`.
- CoinGecko PnL is passed through and labelled "(CoinGecko)". SID never computes PnL from its own data. The figure is hidden when implausible (`rules.PNL_PLAUSIBLE_MAX_USD`, $1B).
- Money math is in `Decimal`. API fields are `float | None`.
- A status without a number never carries a number (`exit_usd` and `cost_pct` stay None).
- No DB migration (nothing is stored). If one is ever added, it must be expand-only (`backend/scripts/lint_migrations.py`).
- After any API change, run `backend/scripts/export_openapi.py`, then `npm run gen:api`. Never hand-edit `schema.d.ts`.
- Gates: `scripts/check.sh --fast --no-docker` must pass before each commit. Run vitest and check.sh from the **uppercase `C:/dev/solana_intelligence_desk`** path, or every suite fails.
- Stage explicit paths only. Branch is `feat/wallet-exit-check`, never `main`. No Claude attribution in commit messages.
- Append to `docs/agent-log/2026-12-0X.md` after each task.
- Feature freeze: **12 Dec 2026**. Target: merged by end of 10 Dec, so 11 Dec stays free for deploy and fixes.

## Constants (put in `backend/app/insights/rules.py`)

| Name | Value | Meaning |
|---|---|---|
| `EXIT_HOLDINGS_MAX` | `5` | holdings valued (≤ 2 CoinGecko pool calls + ≤ 1 Jupiter cross-check each, per uncached request) |
| `EXIT_CANDIDATES_MAX` | `30` | open rows priced in the one `tokens/multi` call (≤ `MULTI_MAX_ADDRESSES` 50) |
| `EXIT_MIN_VALUE_USD` | `Decimal(5)` | holdings worth less than $5 at current price are skipped |
| `EXIT_SHORTFALL_MAJOR_SHARE` | reuse `ALONE_SHARE` (0.4) | one holding is named when it accounts for ≥ 40% of the total shortfall |

## Review Focus

1. **USDC itself is among the holdings.** Do not model or quote it. Expect `source == "not_needed"`, `exit_usd == value_usd` and `cost_pct == 0`, with no pool or Jupiter call for it. Test: `test_usdc_holding_is_not_valued` (Task 3).
2. **A holding with no current price** (missing from `tokens/multi`, or `price_usd` null). It is dropped from the ranking, not guessed, and `unpriced` counts it. Test: `test_unpriced_candidates_are_counted_not_guessed` (Task 1).
3. **Jupiter fails or has no key.** Modelled rows keep their CoinGecko figures and lose only the cross-check. A row whose pool is not modelled and whose quote fails has `source == "none"`, no numbers, and is left out of the totals; the sentence says how many were left out. Tests: `test_jupiter_down_keeps_model_rows`, `test_unmodelled_and_unquoted_row_left_out` (Task 3).
3b. **The pool type is not modelled** (Orca, Meteora and others). Jupiter's quote stands in as the headline, with `source == "jupiter_fallback"` and `model.status == "unsupported_pool_model"`, so the UI can say why. Test: `test_unmodelled_pool_falls_back_to_jupiter_labelled` (Task 3).
3c. **A whole holding larger than the pool.** The constant-product formula returns a large cost and does not fail. Show it as it is, with no cap and no verdict. Test: `test_holding_larger_than_pool_shows_high_cost` (Task 2b).
4. **The wallet has PnL rows but none open** (a fully exited trader, or a program address). The response is 200 with `holdings: []`, an explanatory `read` fact and no totals. Test: `test_no_open_holdings_gives_empty_with_reason` (Task 3).
5. **Huge or implausible amounts** (a pooled or program address with a net of 1e15 tokens, or totals over $1B). If the PnL totals are implausible, `unavailable["holdings"] = "implausible_values"`. A single row whose value is over the cap is dropped. Test: `test_implausible_rows_dropped` (Task 1).

---

## File map

| File | Responsibility |
|---|---|
| `backend/app/intelligence/holdings.py` (new) | Pure: PnL doc + prices → ranked `HoldingEstimate` list |
| `backend/app/insights/exit.py` (new) | Pure: `WalletExit` rows → `list[Statement]` |
| `backend/app/services/depth.py` | extract `pool_model()` (pools + composition → reserves) and a public `amm_row()`; `get_token_depth` calls them, behaviour unchanged |
| `backend/app/services/wallet_exit.py` (new) | I/O: pnl + multi + `pool_model` per holding (+ optional Jupiter cross-check) → `WalletExit` |
| `backend/app/domain/schemas.py` | `ExitRoute`, `ExitHolding`, `WalletExit` |
| `backend/app/insights/rules.py` | constants above |
| `backend/app/api/v1/wallets.py` | `GET /{address}/exit` |
| `frontend/src/components/profile/WalletExit.tsx` (new) | panel + container (lazy fetch) |
| `frontend/src/app/wallet/[address]/page.tsx` | mount the panel |
| `docs/methodology.md`, `frontend/src/app/methodology/page.tsx` | "Wallet exit check" section, changelog 1.4 |
| `backend/tests/stub_server.py`, `frontend/e2e/wallet.spec.ts` | e2e data + test |

---

### Task 1: Holdings estimate from CoinGecko PnL (pure) — est. 1.5 h

**Files:**
- Create: `backend/app/intelligence/holdings.py`
- Modify: `backend/app/insights/rules.py` (constants)
- Test: `backend/tests/unit/test_holdings.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class HoldingEstimate: mint: str; symbol: str | None; name: str | None; decimals: int; amount: Decimal; price_usd: Decimal; value_usd: Decimal; unrealized_pnl_usd: Decimal | None`
  - `def open_rows(raw: Any) -> list[dict[str, Any]] | None`: the `token_stats` rows on `solana` with non-null `unrealized_pnl_usd`, net > 0 and a valid `decimals` (an int from 0 to 18). It returns **None** when either PnL total is implausible (`abs > PNL_PLAUSIBLE_MAX_USD`). Rows come back sorted by the implied value `net × (avg_buy + unrealized / net)`, descending, then by mint, capped at `EXIT_CANDIDATES_MAX`. Rows with a non-positive implied value sort last.
  - `def estimate_holdings(rows: list[dict[str, Any]], prices: dict[str, Decimal]) -> tuple[list[HoldingEstimate], int]`: priced holdings with `value = net × price ≥ EXIT_MIN_VALUE_USD` and `value ≤ PNL_PLAUSIBLE_MAX_USD`, sorted by value descending then mint, capped at `EXIT_HOLDINGS_MAX`. The second item is `unpriced`, the number of rows with no price.
  - `def prices_from_multi(raw: Any) -> dict[str, Decimal]`: mint → `price_usd` from a `tokens/multi` doc. It skips non-finite and non-positive prices.

- [ ] **Step 1: Write the failing tests** using `load_fixture("wallet_pnl_1")`:

```python
def test_open_rows_keeps_only_open_positive_net():
    rows = open_rows(load_fixture("wallet_pnl_1"))
    syms = [r["symbol"] for r in rows]
    assert set(syms) == {"SOL", "RAY", "BOME", "JUP", "$MYRO"}  # the 5 non-null unrealized rows
    assert syms[0] == "SOL"  # largest implied value

def test_closed_and_transfer_in_rows_excluded():
    rows = open_rows(load_fixture("wallet_pnl_0"))
    assert "PYTH" not in [r["symbol"] for r in rows]  # 0 bought, 11 sold: net < 0

def test_estimate_values_and_cap():
    rows = open_rows(load_fixture("wallet_pnl_1"))
    prices = {r["address"]: Decimal("1") for r in rows}
    held, unpriced = estimate_holdings(rows, prices)
    assert len(held) <= EXIT_HOLDINGS_MAX and unpriced == 0
    sol_row = next(r for r in rows if r["symbol"] == "SOL")
    sol = next(h for h in held if h.symbol == "SOL")
    assert sol.amount == Decimal(sol_row["total_buy_token_amount"]) - Decimal(sol_row["total_sell_token_amount"])
    assert sol.value_usd == sol.amount  # price 1

def test_unpriced_candidates_are_counted_not_guessed(): ...  # prices = {} -> ([], len(rows))
def test_below_min_value_skipped(): ...                       # price making value 4.99 -> dropped; 5.00 kept
def test_implausible_rows_dropped(): ...                       # doctored total_realized 2e9 -> open_rows is None; one row value > 1e9 -> dropped
def test_prices_from_multi_reads_fixture():
    p = prices_from_multi(load_fixture("onchain_tokens_multi_top_pools"))
    assert p and all(v > 0 for v in p.values())
```

- [ ] **Step 2: Run** `cd C:/dev/solana_intelligence_desk/backend && uv run pytest tests/unit/test_holdings.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `holdings.py` and the constants. Parse numbers with `Decimal(str(x))`, the way `_dec` does in `services/depth.py`. Move `_dec` into `app/domain/schemas.py` as `to_decimal`, or duplicate it locally. Do not import a private name across modules.
- [ ] **Step 4: Run** the same command. Expected: PASS. Then run `uv run ruff check app tests && uv run mypy app`.
- [ ] **Step 5: Commit** `feat(wallets): estimate open holdings from CoinGecko PnL swap net`.

---

### Task 2: Schemas and sentences — est. 1.5 h

**Files:**
- Modify: `backend/app/domain/schemas.py` (after `WalletProfile`)
- Create: `backend/app/insights/exit.py`
- Test: `backend/tests/unit/test_insights_exit.py`

**Interfaces:**
- Produces (schemas):

```python
class ExitRoute(BaseModel):
    """Jupiter's quote for selling the whole estimated holding in one go, against USDC (cross-check)."""
    status: Literal["ok", "stale", "no_route", "unavailable", "not_needed"]
    exit_usd: float | None = None      # USDC out (outAmount / 1e6)
    cost_pct: float | None = None      # all-in vs CoinGecko price: 1 - USDC out / (amount x price), as depth.py since f41a75c
    hops: int | None = None
    quoted_at: datetime | None = None

class ExitHolding(BaseModel):
    mint: str
    symbol: str | None = None
    name: str | None = None
    amount: float                      # estimated tokens held (bought - sold, CoinGecko)
    price_usd: float
    value_usd: float                   # amount * price_usd ("paper value")
    # The headline, CoinGecko first:
    source: Literal["pool_model", "jupiter_fallback", "not_needed", "none"]
    exit_usd: float | None = None      # what selling the whole holding in one go returns (headline)
    cost_pct: float | None = None      # exit cost of the headline figure
    model: AmmDepth                    # reused from depth: status ok | unsupported_pool_model | no_reserves
    pool: DepthPool | None = None      # the pool the model used (dex, fee, fee source)
    route: ExitRoute                   # Jupiter cross-check (or the fallback headline when source == "jupiter_fallback")
    unrealized_pnl_usd: float | None = None  # CoinGecko's, passed through
    pnl_after_exit_usd: float | None = None  # unrealized - (value_usd - exit_usd); None unless exit_usd present  [CUTTABLE]

class WalletExit(BaseModel):
    address: str
    quote_asset: Literal["USDC"] = "USDC"
    holdings: list[ExitHolding] = []
    open_positions: int = 0            # open rows CoinGecko reported (before price/min/cap)
    unpriced: int = 0
    total_value_usd: float | None = None   # over rows with a headline number only (source != "none")
    total_exit_usd: float | None = None
    total_cost_pct: float | None = None
    read: list[Statement] = []
    note: str                          # the coverage/limits paragraph (fixed copy below)
    unavailable: dict[str, str] = {}   # "holdings": data_unavailable | implausible_values; "prices": data_unavailable; "cross_check": unavailable (no Jupiter key)
    quoted_at: datetime | None = None
    as_of: datetime
    stale: bool = False
```

- Produces (sentences): `def exit_read(x: WalletExit) -> list[Statement]` in `app/insights/exit.py`.

**Fixed copy** (the implementer uses it verbatim; `fmt_usd` / `fmt_pct` from `app/reports/narrative.py`, `fmt_size` style for money):
- Note: `"Holdings are estimated from CoinGecko's record of this wallet's swaps: tokens bought minus tokens sold, for tokens CoinGecko still counts as open. Tokens received or sent by transfer, staked or lent are not seen, so a holding shown here may have moved and others may be missing. Returns come from SID's constant-product model of each token's largest pool on CoinGecko reserves, with Jupiter's quote beside it as a cross-check. Where a pool type is not modelled, Jupiter's quote stands in and says so. These are estimates, not guaranteed fills."`
- Fact (≥1 row with a headline number): `"The {n} largest estimated holdings are worth about {total_value} at current prices. Sold in one go, each through its largest pool, they would return about {total_exit}, {total_cost_pct} less."`
- Fact (m ≥ 1 rows used the Jupiter fallback): `"For {m} of them the pool type is not modelled, so Jupiter's quote is used instead."`
- Analysis (one row's shortfall ≥ `ALONE_SHARE` of the total shortfall, and the total shortfall is > 0): `"{symbol} accounts for most of that gap: {row_gap} of {total_gap}."`
- Fact (k rows had no number from either source): `"{k} of the {n} holdings had neither a pool model nor a Jupiter quote, so they are left out of these totals."`
- Fact (no open holdings): `"CoinGecko's record shows no open token holdings worth at least $5 for this wallet."`

- [ ] **Step 1: Write the failing tests.**
  - `test_headline_fact_numbers`: 3 ok rows with values 1000, 500, 100 and exits 950, 480, 70. Asserts the text contains `"$1.6K"`, `"$1.5K"` and `"6.3% less"`, and that `kind == "fact"`.
  - `test_major_share_named`: in that case the 70 row has a gap of 30 of 100, so nothing is named. With the gaps changed to 60 of 100, the analysis names the symbol.
  - `test_missing_numbers_counted`: 1 row has `source == "none"`. The sentence says "1 of the 3 holdings".
  - `test_fallback_rows_named`: 1 row has `source == "jupiter_fallback"`. The read says "For 1 of them the pool type is not modelled".
  - `test_empty_holdings_sentence`.
  - `test_exit_read_has_no_advice_words`: run `advice_words` over the output of every branch above. Expect `[]`. Also assert that no text matches `/your position|swap|execute|\bbuy/i`.
- [ ] **Step 2: Run** `uv run pytest tests/unit/test_insights_exit.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** the schemas and `exit_read`.
- [ ] **Step 4: Run.** Expected: PASS. Then run `uv run ruff check app tests && uv run mypy app`.
- [ ] **Step 5: Commit** `feat(wallets): exit check schemas and sentences`.

---

### Task 2b: Extract the pool model from `services/depth.py` (refactor, no behaviour change) — est. 1 h

**Files:**
- Modify: `backend/app/services/depth.py`
- Test: `backend/tests/unit/test_depth_pool_model.py` (new). The existing depth tests must pass unchanged.

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class PoolModel: pool: DepthPool | None; reserves: _Reserves | None; price_fallback: Decimal | None; unsupported: bool; as_ofs: list[datetime]; stale: bool`
  - `async def pool_model(session: AsyncSession, client: CoinGeckoClient, mint: str) -> PoolModel`. This is the "largest supported pool + composition" block of `get_token_depth`, moved as it is: `fetch_token_pools` → `_best_supported_pool` → `onchain_pool_composition` → `pool_fee` → `_orient`. `unsupported = pool is None and not pools_failed`. `NotFound` still propagates.
  - `def amm_row(model: PoolModel, size_usd: float, price_usd: Decimal | None) -> AmmDepth`. It returns `_AMM_NONE` when `unsupported`, else `_amm_row(model.reserves, size_usd, price_usd or model.price_fallback)`.
- `get_token_depth` now calls `pool_model` and `amm_row`. Its output must be byte-for-byte the same on the existing fixtures.

- [ ] **Step 1: Write the failing tests.** `test_pool_model_matches_depth_rows` builds the same respx stubs as `tests/integration/test_depth_route.py` and asserts that `amm_row(await pool_model(...), 10_000, price)` equals that test's $10K model row. Also add `test_unsupported_pool_flag` and `test_holding_larger_than_pool_shows_high_cost`: a size larger than the quote reserve gives `status == "ok"` and `cost_pct` above 50, with no exception.
- [ ] **Step 2: Run.** Expected: FAIL (helpers missing).
- [ ] **Step 3: Refactor.** Then run `uv run pytest tests -q -k depth`. Expected: PASS, with every existing depth test unchanged.
- [ ] **Step 4: Commit** `refactor(depth): reusable pool_model/amm_row for the wallet exit check`.

---

### Task 3: Service and route — est. 3 h

**Files:**
- Create: `backend/app/services/wallet_exit.py`
- Modify: `backend/app/api/v1/wallets.py`
- Test: `backend/tests/unit/test_wallet_exit_service.py` (fakeredis + respx; the setup follows `tests/integration/test_depth_route.py` but needs no DB, because nothing is stored). Also add one route test in `backend/tests/integration/test_wallet_profile_route.py`.

**Interfaces:**
- Consumes: `open_rows`, `estimate_holdings`, `prices_from_multi` (Task 1); `WalletExit`, `ExitHolding`, `ExitRoute`, `exit_read` (Task 2); `pool_model`, `amm_row` (Task 2b); `CoinGeckoClient.wallet_pnl`, `CoinGeckoClient.onchain_tokens_multi`, `JupiterClient.quote`, `USDC_MINT`, `_sig3`. Promote `_sig3` to a public `sig3` in `services/depth.py` and keep `_sig3 = sig3` for the existing test import.
- Produces: `async def get_wallet_exit(session: AsyncSession, client: CoinGeckoClient, jup: JupiterClient, address: str) -> WalletExit` and the route `GET /api/v1/wallets/{address}/exit` with `response_model=WalletExit`.

Behaviour the tests pin down:
- `wallet_pnl` fails (upstream error) → 200, `unavailable["holdings"] = "data_unavailable"`, `holdings == []`. `open_rows` returns None → `"implausible_values"`. The panel is a separate part, so the route never 5xxs for upstream reasons.
- `tokens/multi` fails → every candidate is unpriced → `holdings == []`, and `unavailable["prices"] = "data_unavailable"`.
- **Pool model per holding (CoinGecko):** `pool_model(session, client, mint)` then `amm_row(model, value_usd, price)`, at size = the holding's whole paper value. Run sequentially; most `fetch_token_pools` calls hit the cache. A `pool_model` upstream error on one holding leaves that row's `model.status == "no_reserves"` and the other rows untouched.
- **Jupiter cross-check (optional):** run **sequentially** (the pacer allows 1 a second on the free key). Raw amount = `sig3(amount × 10**decimals)`. When `jup.available` is False, every route is `unavailable` and `unavailable["cross_check"] = "unavailable"`, and modelled rows still have headlines.
- **Headline choice:** `model.status == "ok"` → `source = "pool_model"`, with `exit_usd`/`cost_pct` from the model. Otherwise, if the route has numbers → `source = "jupiter_fallback"`. Otherwise → `source = "none"`, with no numbers. USDC → `"not_needed"`.
- Route mapping mirrors `_route_from_quote`, except that `exit_usd` comes from `outAmount / 1e6`. `UpstreamBadRequest` with status 400, 404 or 422 → `no_route`; any other failure → `unavailable`.
- Totals cover only rows with `source != "none"` and add up **headline** figures. `total_cost_pct = (Σvalue − Σexit) / Σvalue × 100`, computed in Decimal. `value_usd` is the **current CoinGecko price × amount**, the same price the pool model is sized with, so model rows are consistent. Jupiter rows use the same basis (shortfall against amount × CoinGecko price, `_route_from_quote` since `f41a75c`), so every row satisfies exit = value × (1 − cost).
- `as_of = min(pnl.as_of, multi.as_of, quote times)`. `stale` is the OR of every part's `stale`.

- [ ] **Step 1: Write the failing tests.**
  - `test_exit_happy_path`: pnl fixture `wallet_pnl_1`; a multi doc built in the test with prices for the 5 open mints; pools and composition stubbed as in `test_depth_route.py` (Raydium or PumpSwap); Jupiter stubbed with `quote_v2_order_jup` and `outAmount` scaled. Asserts 5 holdings sorted by value, each `source == "pool_model"` with `route.status == "ok"` beside it, totals equal the sum of the model figures, and `read[0].kind == "fact"`.
  - `test_only_quote_path_called`: every Jupiter request path equals `ORDER_PATH` and has no `taker` param.
  - `test_usdc_holding_is_not_valued`: a pnl row for `USDC_MINT` gives `source == "not_needed"` and `exit_usd == value_usd`. No pool or Jupiter call is made for it.
  - `test_jupiter_down_keeps_model_rows`: every quote returns 429 twice. Every row still has `source == "pool_model"` with numbers, every `route.status == "unavailable"`, and the totals are unchanged.
  - `test_unmodelled_pool_falls_back_to_jupiter_labelled`: one holding's only pool is Orca, so `model.status == "unsupported_pool_model"` and `source == "jupiter_fallback"`, with Jupiter's numbers. The read names it.
  - `test_unmodelled_and_unquoted_row_left_out`: as above, with that quote returning 400. The row has `source == "none"` and no numbers, and the read says "1 of the 5 holdings".
  - `test_no_route_status`: a Jupiter 400 gives `route.status == "no_route"` with no route numbers.
  - `test_no_open_holdings_gives_empty_with_reason`: a pnl doc with every `unrealized_pnl_usd` set to null gives `holdings == []`, `open_positions == 0` and the empty sentence.
  - `test_pnl_upstream_failure_degrades`: a pnl 503 gives `unavailable["holdings"] == "data_unavailable"`.
  - `test_no_jupiter_key`: `unavailable["cross_check"] == "unavailable"`, no Jupiter call is made, and modelled rows still have headlines.
  - `test_jupiter_key_never_logged`: use `capture_logs`, the same as in the depth tests.
  - Route test (integration file): `GET /api/v1/wallets/{bad}/exit` → 422. A valid address → 200 with the `WalletExit` shape. The route is NOT exempt: assert that an upstream miss increments the per-IP `upstream_miss` counter, copying the existing profile-route test pattern.
- [ ] **Step 2: Run** `uv run pytest tests/unit/test_wallet_exit_service.py -q`. Expected: FAIL.
- [ ] **Step 3: Implement** `get_wallet_exit`. Then add the route in `api/v1/wallets.py`, with the same dependencies as `wallet_profile` plus the DB session (for `fetch_token_pools`) and `jup: Annotated[JupiterClient, Depends(get_jupiter)]`, and the same "never exempt" comment.
- [ ] **Step 4: Run** `scripts/check.sh --fast --no-docker` from `C:/dev/solana_intelligence_desk`. Expected: all green.
- [ ] **Step 5: Commit** `feat(wallets): GET /wallets/{address}/exit (pool model on CoinGecko reserves, Jupiter cross-check)`.

---

### Task 4: Frontend panel — est. 3 h

**Files:**
- Run: `cd backend && uv run python scripts/export_openapi.py`, then `cd frontend && npm run gen:api`. Add the `WalletExit`, `ExitHolding` and `ExitRoute` aliases to `frontend/src/lib/api/types.ts`.
- Create: `frontend/src/components/profile/WalletExit.tsx`, `frontend/src/components/profile/WalletExit.test.tsx`
- Modify: `frontend/src/app/wallet/[address]/page.tsx` (mount after `TokenActivityTable`, before `RecentTrades`)

**Interfaces:**
- Consumes: `GET /api/v1/wallets/{address}/exit` → `WalletExit`.
- Produces: `export const EXIT_TITLE = "What would its largest holdings return if sold in one go?"`, `export function WalletExitSection({ data }: { data: WalletExit })` (pure, tested) and `export function WalletExitPanel({ address }: { address: string })` (a container with `useQuery` + `apiClient`, following the `LiquidityDepth` container at line ~350).

UI decisions:
- `Card` with `EXIT_TITLE`. The aside reads "Estimate from CoinGecko swaps · pool model on CoinGecko reserves".
- Read sentences go through `Statement`.
- `DataTable` with `caption="Estimated holdings of this wallet and what each would return if sold in one go"`. Columns: Token (link to `/token/{mint}`), Est. amount, Paper value, **Returns** (headline), **Exit cost (%)** (headline), **Source** ("Pool model (Raydium, fee 0.25%)" / "Jupiter quote (pool type not modelled)" / "Already USDC"), **Jupiter cross-check** (dollars and %, or a status), Unrealized PnL (CoinGecko), After exit **[cuttable]**. The headline columns use the same wording as the token page's exit-cost cards (`exitFigure` in `LiquidityDepth.tsx`), so the two views read alike.
- A status cell shows text and never a number: `source == "none"` → "No estimate"; cross-check `no_route` → "No route found", `unavailable` → "Quote unavailable", `not_needed` → "Already USDC".
- `AsOfBadge`, `CoinGeckoAttribution`, and the `note` as small muted text with `data-testid="exit-note"`.
- States: `CardSkeleton` while loading. On error, show "Exit quotes could not be loaded right now." with a retry button that calls `refetch()`. For `holdings: []`, show the read sentence only.
- No input fields, no buttons other than retry, and no wallet-connect wiring.

- [ ] **Step 1: Write the failing tests** in `WalletExit.test.tsx`:
  - `renders totals and rows` (a fixture object with 2 holdings).
  - `status rows show text, never a number` (a `source == "none"` row has no `$` in its Returns cell; a `no_route` cross-check cell has no `$`).
  - `pool model leads, Jupiter beside it`: the Source cell reads "Pool model…", and the Jupiter cross-check column holds the quote.
  - `fallback row says why`: a `jupiter_fallback` row's Source reads "Jupiter quote (pool type not modelled)".
  - `never uses position or trading wording`: `expect(container.textContent).not.toMatch(/your position|swap|trade now|buy|execute/i)`.
  - `empty holdings shows the sentence and no table`.
  - `container fetches /wallets/{address}/exit`, with the fetch mocked as in `LiquidityDepth.test.tsx:170`.
- [ ] **Step 2: Run** `cd C:/dev/solana_intelligence_desk/frontend && npx vitest run src/components/profile/WalletExit.test.tsx`. Expected: FAIL.
- [ ] **Step 3: Implement** the component and mount it on the page.
- [ ] **Step 4: Run** the vitest file, then `npm run lint && npx tsc --noEmit`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(frontend): wallet exit check panel on the wallet profile`.

---

### Task 5: Methodology, e2e, docs — est. 2 h

**Files:**
- Modify: `docs/methodology.md`. Add a section `## Wallet exit check` after `## Exit cost (market depth)`, bump the header to v1.4, and add changelog line `1.4: wallet exit check (estimated holdings from CoinGecko PnL, pool model on CoinGecko reserves per holding, Jupiter cross-check)`.
- Modify: `frontend/src/app/methodology/page.tsx`. Add `<section id="wallet-exit">` after `#depth`, with the same content in short form, plus the changelog entry.
- Modify: `backend/tests/stub_server.py`. For the pnl route, return `wallet_pnl_0` with **two extra open `token_stats` rows** whose mints are in `TOKENS`: a JUP row (`unrealized_pnl_usd` non-null, net > 0) and a USDC row. Add these on a deepcopy so that the existing profile figures for other mints do not change. `tokens/multi` and the Jupiter stub already serve JUP.
- Modify: `frontend/e2e/wallet.spec.ts`
- Modify: `docs/coingecko-integration.md`. In the `wallet_pnl` row, add "and the wallet exit check (holdings estimate)", plus one row for the exit route's call pattern.

Methodology content (the facts that must appear):
- Holdings = bought − sold from CoinGecko's PnL record, only for rows that CoinGecko marks open (`unrealized_pnl_usd` present). State the transfer, staking and LP blind spots.
- Ranking: current CoinGecko on-chain price × amount. Take the top 5 at $5 or more.
- Return and exit cost: SID's constant-product model of the token's largest supported pool (Raydium, PumpSwap) on CoinGecko reserves, for the whole holding sold in one go. This is the same model as the token page's exit-cost cards.
- Cross-check: one Jupiter quote per holding against USDC, for the whole amount, rounded to 3 significant digits for caching. It stands in as the headline only where the pool type is not modelled or has no reserve data, and is labelled so.
- Totals add up headline figures over rows that have one. Every cost, model or Jupiter, is the shortfall against the holding's value at CoinGecko's price, so exit = value × (1 − cost) on every row.
- "Unrealized PnL" is CoinGecko's figure, passed through. "After exit" = that figure minus the headline exit cost in dollars (only if the column ships).
- No ratings, no advice, and no transaction is ever prepared.

- [ ] **Step 1: Write the failing e2e test** `test("wallet profile shows the exit check with a quoted holding")`: go to a wallet page, expect heading `EXIT_TITLE` to be visible, expect the table "Estimated holdings of this wallet and what each would return if sold in one go" to have ≥1 row with a Source cell starting "Pool model", expect the text "Already USDC", expect `exit-note` to contain "not guaranteed fills", and expect the page text not to match `/your position|swap|execute/i`. The stub's JUP pools must include a Raydium or PumpSwap pool with composition (the depth e2e already serves one for the token page).
- [ ] **Step 2: Run** `scripts/e2e.sh` (or just the wallet spec). Expected: FAIL before the stub change.
- [ ] **Step 3: Implement** the stub change and the docs.
- [ ] **Step 4: Run** the e2e wallet spec and `scripts/check.sh` (full, with gitleaks if Docker is up). Expected: PASS.
- [ ] **Step 5: Commit** `docs(methodology): wallet exit check v1.4; e2e for the exit panel`. Then append to the agent log.

---

## Budget and rate limits (summary for reviewers)

Per uncached exit request:
- CoinGecko: **0–12 calls**. `wallet_pnl` is usually a hit, because the profile fetched it within the hour (1 h fresh, 6 h stale). `tokens/multi` is 1 call (10 min fresh, 30 min stale). Pool model: up to 2 per holding (`fetch_token_pools`, often cached or stored; `pool_composition`), so ≤ 10 for 5 holdings. These are the same cached keys the token page's depth panel uses, so popular tokens are shared hits.
- Jupiter (cross-check only): **≤ 5 calls**. Each is cached 60 s fresh and 10 min stale. They are paced at the key's rate, so on the free key 5 quotes take about 5 s. The pool-model figures do not wait on them; if needed, the panel can render the model first and fill the cross-check column after.
- Under concurrency, the pacer's 8 s queue cap raises `UpstreamBudgetExceeded`. That row's cross-check is `unavailable`, and its headline is unaffected if it was modelled.
- The route is per-IP `read_rate_limit` and `UPSTREAM_MISS` (20 a minute), never exempt.
- Worst case against the CoinGecko interactive budget: about 12 calls per uncached wallet view, typically 2–4. No scheduled job is added. If the budget guard refuses, the pool-model part degrades per row (`no_reserves`) and Jupiter stands in where it can.

## Cut list (in order, if the 12 Dec freeze is at risk)

1. The "After exit" column (`pnl_after_exit_usd`): drop the field and the column. About 30 min saved.
2. The analysis sentence naming the biggest gap.
3. `EXIT_HOLDINGS_MAX` 5 → 3 (fewer calls, faster panel).
4. The Jupiter cross-check column (keep Jupiter only as the labelled fallback for unmodelled pools). This saves most Jupiter calls.
5. The e2e test (keep unit and vitest).
Never cut: the pool model as the headline, the coverage note, the wording test, and the advice-words test.

**Total estimate:** about 12 h (Task 2b adds about 1 h), or 1.5 working days (8–9 Dec), leaving 10–11 Dec for deploy and buffer.

## Deferred to the multi-wallet phase (not in this plan)

- Paste several addresses (for example up to 5) on a dedicated `/exit` page, with a per-wallet section and an aggregate across wallets. Aggregation means summing amounts per mint **before** quoting, because selling A and B together costs more than A + B quoted separately.
- Compare view: the same token held by several wallets, and the share of total exit shortfall per wallet.
- Pool models for more DEX types (concentrated liquidity, DLMM), so fewer holdings need the Jupiter fallback.
- Custom haircut sizes ("half the holding"), a response-level Redis cache of the whole `WalletExit`, report integration (`ReportPayload` v4).
- Holdings from a balance source if RPC is ever allowed (this replaces D1's estimate).

## Decided

- **CoinGecko first (7 Dec, by the user):** headline figures come from the pool model on CoinGecko reserves, and Jupiter is a cross-check or a labelled fallback. This matches the token page's exit-cost cards (commit `ab2ba52`).

## Open questions for the user (recommendations in brackets)

1. **D1 (data source):** [recommend: accept, with the blind spot stated on the page] accept "bought − sold from CoinGecko PnL, open rows only" as the holdings estimate, with the transfer blind spot stated on the page? Or drop the feature, given that RPC is ruled out?
2. **N:** value the top 5 holdings, or 3, or 10? Is the $5 minimum OK? [recommend: 5 and $5]
3. **Name and copy:** the panel title is "What would its largest holdings return if sold in one go?" Keep "Bag check" out of the UI, because "bag" is slang and close to position wording. Is that fine? [recommend: yes]
4. **After-exit PnL column:** ship it (it matches Fillable's "profit left after selling") or cut it? With the pool model leading, both inputs are now CoinGecko-based, but it still mixes CoinGecko's PnL estimate with SID's model. [recommend: cut]
5. **Placement:** a panel on the wallet profile (loads lazily, profile unchanged), or a tab? This plan assumes the panel. [recommend: panel]
6. **Methodology version:** bump to 1.4, or fold this into 1.3 since 1.3 is not yet in production? [recommend: 1.4]
