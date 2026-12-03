"""Thresholds and small helpers shared by the overview and token insights. Pure: no I/O.

Every threshold that decides a sentence lives here, so docs/methodology.md can list them and a
change shows up in one place.
"""

import math
import statistics
from collections.abc import Iterable
from typing import Literal

from app.domain.schemas import MarketQuote, SolDay, StableKind, TokenRow

# -- thresholds ------------------------------------------------------------------------------

FLAT_PCT = 0.5  # |24h change| under this counts as flat in breadth (up > +0.5, down < -0.5)
SOL_FLAT_PCT = 0.5  # |SOL 24h change| under this: a flat day (neutral wording)
WITH_SOL_PTS = 2.0  # within +/- 2.0 percentage points of SOL's 24h change = moved with SOL
UNUSUAL_VVM = 1.0  # volume_vs_median >= 1.0, i.e. 24h volume >= 2x the 7-day median day
UNUSUAL_MIN_VOLUME_USD = 100_000.0  # ... on at least $100K of 24h volume
THIN_LIQUIDITY_USD = 250_000.0  # on-chain liquidity under $250K (or missing) = thin market
DEEP_LIQUIDITY_USD = 1_000_000.0  # on-chain liquidity over $1M = deep
NEW_POOL_DAYS = 7.0  # a pool created within 7 days of the data time is new
HOT_TURNOVER = 20.0  # pool 24h volume / reserves >= 20 = trading far beyond its liquidity

BROAD_SHARE = 0.7  # >= 70% of tokens down (up): broad decline (rally)
MOST_SHARE = 0.55  # >= 55%: most tokens fell (rose)
CONCENTRATED_TOP5 = 0.6  # top five >= 60% of volume: concentrated
FAIRLY_CONCENTRATED_TOP5 = 0.4  # >= 40%: fairly concentrated
DEEP_MAJORITY = 0.5  # deep tokens < 50% of those with liquidity: thin outside the top
FOLLOW_MOSTLY = 0.6  # >= 60% within the SOL band: "Mostly, yes."
FOLLOW_PARTLY = 0.3  # >= 30%: "Partly."; below: "Mostly not."
HEADLINE_MAJORITY = 0.5  # at least half moved with SOL: "and N of M ...", else "but only"

BUYS_LED_RATIO = 1.1  # buys / sells >= 1.1: buys outnumbered sells
SELLS_LED_RATIO = 0.91  # buys / sells <= 0.91: sells outnumbered buys

BIG_GAIN_PCT = 5.0  # card: tokens that gained more than 5%
BIG_LOSS_PCT = 10.0  # card: tokens that lost more than 10%
SOL_WEEK_TODAY_PCT = 2.0  # |SOL 24h| >= 2: split the week into "before today" and today

VOL_FAR_BUSIER = 1.0  # volume bands on volume_vs_median (multiple = 1 + value)
VOL_BUSIER = 0.25
VOL_QUIETER = -0.25
VOL_PRICE_MOVE_PCT = 2.0  # SOL volume card: "as the price fell/rose" when |24h| >= 2
TOKEN_BIG_MOVE_PCT = 5.0  # token read: "even with a X% price move" when |24h| >= 5 ...
# ... and volume_vs_median below VOL_BUSIER.

IN_LINE_PTS = 1.0  # token vs SOL: |difference| under 1 point = in line with SOL
POOL_SHARE_GAP = 0.1  # top pool volume share vs liquidity share: 10 points either way
DEX_SHARE_LOW = 0.25  # DEX share of all-market volume under 25%: "Only X%"
DEX_SHARE_MID = 0.6  # under 60%: "About X%"; otherwise "Most"

# Fallback stablecoin rule (used only when a token has no CoinGecko category flag).
STABLE_PRICE_MIN = 0.95
STABLE_PRICE_MAX = 1.5
STABLE_DOLLAR_MAX = 1.05  # up to $1.05 a dollar stablecoin, above a yield-bearing one
STABLE_7D_MAX_PCT = 1.0
STABLE_24H_MAX_PCT = 2.0

GLANCE_TOP = 5
UNUSUAL_BARS = 8
GROUP_TOP = 5
MONEY_ROWS = 10
REL_DIGITS = 9  # round differences so 2.0000000000000004 counts as exactly 2.0

MINUS = "−"

# -- numbers ---------------------------------------------------------------------------------


def ok(v: object) -> float | None:
    """A finite number or None."""
    if isinstance(v, bool) or not isinstance(v, int | float):
        return None
    f = float(v)
    return f if math.isfinite(f) else None


def median(values: Iterable[float | None]) -> float | None:
    vals = [f for f in (ok(v) for v in values) if f is not None]
    return statistics.median(vals) if vals else None


def diff(a: float, b: float) -> float:
    return round(a - b, REL_DIGITS)


_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]


def word(n: int) -> str:
    return _WORDS[n] if 0 <= n < len(_WORDS) else str(n)


def cap_word(n: int) -> str:
    w = word(n)
    return w[0].upper() + w[1:]


def p1(n: float) -> str:
    return f"{abs(n):.1f}"


def sgn(n: float) -> str:
    """+1.2% / −1.2% / 0.0%."""
    sign = "+" if n > 0 else MINUS if n < 0 else ""
    return f"{sign}{p1(n)}%"


def pct0(fraction: float) -> str:
    return f"{fraction * 100:.0f}%"


def times(multiple: float) -> str:
    return f"{multiple:.1f}×"


def ordinal(n: int) -> str:
    if 11 <= n % 100 <= 13:
        return f"{n}th"
    return f"{n}" + {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def plural(n: int, one: str, many: str) -> str:
    return one if n == 1 else many


_DEX_NAMES = {
    "raydium": "Raydium",
    "raydium-clmm": "Raydium CLMM",
    "raydium-cpmm": "Raydium CPMM",
    "orca": "Orca",
    "meteora": "Meteora",
    "meteora-dlmm": "Meteora DLMM",
    "meteora-damm-v2": "Meteora DAMM v2",
    "pumpswap": "PumpSwap",
    "pump-fun": "Pump.fun",
    "phoenix": "Phoenix",
    "lifinity-v2": "Lifinity v2",
}


def dex_name(dex: str | None) -> str | None:
    if not dex:
        return None
    return _DEX_NAMES.get(dex, dex.replace("_", " ").replace("-", " ").title())


# -- stablecoins -----------------------------------------------------------------------------


def stable_kind_by_price(market: MarketQuote | None) -> StableKind | None:
    """Fallback rule: price within $0.95-$1.50, |7d change| <= 1% and |24h change| <= 2%
    (missing 24h counts as 0). Up to $1.05 a dollar stablecoin, above a yield-bearing one."""
    if market is None:
        return None
    price, c7 = ok(market.price_usd), ok(market.change_7d_pct)
    if price is None or c7 is None:
        return None
    if not STABLE_PRICE_MIN <= price <= STABLE_PRICE_MAX:
        return None
    if abs(c7) > STABLE_7D_MAX_PCT or abs(ok(market.change_24h_pct) or 0.0) > STABLE_24H_MAX_PCT:
        return None
    return "dollar" if price <= STABLE_DOLLAR_MAX else "yield"


def stable_kind(row: TokenRow) -> StableKind | None:
    """CoinGecko category flags when known; the price rule only when both flags are None."""
    if row.is_yield_stable is None and row.is_stablecoin is None:
        return stable_kind_by_price(row.market)
    if row.is_yield_stable:
        return "yield"
    if row.is_stablecoin:
        return "dollar"
    return None


# -- days and bands --------------------------------------------------------------------------


def sol_day(sol_change: float) -> SolDay:
    if abs(sol_change) < SOL_FLAT_PCT:
        return "flat"
    return "down" if sol_change < 0 else "up"


def vol_band(v: float) -> str:
    if v >= VOL_FAR_BUSIER:
        return "far busier than usual"
    if v >= VOL_BUSIER:
        return "busier than usual"
    if v > VOL_QUIETER:
        return "about normal"
    return "quieter than usual"


Direction = Literal["up", "down"]


def direction(n: float) -> Direction:
    return "down" if n < 0 else "up"
