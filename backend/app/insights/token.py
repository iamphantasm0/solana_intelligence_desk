"""Token page insights: "the read" (four sentences) and the context lines that place the
token's headline figures among the non-stablecoin tracked tokens (SOL included). Every rank
quotes that one population N: "of N tracked tokens", "of N-1 other tracked tokens", or a named
subset when some tokens lack the metric. Pure: no I/O.

SOL's changes and the comparison population come from the same tracked core snapshot that the
overview uses, so a token page and the overview never quote different SOL figures.
"""

from collections.abc import Callable, Mapping, Sequence

from app.domain.schemas import (
    ContextLine,
    LiquiditySummary,
    MarketQuote,
    Metric,
    OnchainStats,
    Statement,
    TokenContext,
    TokenRow,
)
from app.insights import rules as r
from app.reports.narrative import fmt_fraction_pct as pct


def _move(n: float) -> str:
    return "unchanged" if n == 0 else f"{r.direction(n)} {r.p1(n)}%"


def relation(token_change: float, sol_change: float) -> tuple[str, float]:
    """("in line" | "behind" | "ahead", points apart) for a token's change against SOL's."""
    d = r.diff(token_change, sol_change)
    if abs(d) < r.IN_LINE_PTS:
        return "in line", abs(d)
    return ("behind" if d < 0 else "ahead"), abs(d)


def _rel_phrase(rel: tuple[str, float], name: str) -> str:
    kind, pts = rel
    if kind == "in line":
        return f"in line with {name}"
    side = "behind" if kind == "behind" else "ahead of"
    return f"{r.p1(pts)} points {side} {name}"


def vs_sol(token_change: float, sol_change: float, name: str = "SOL") -> str:
    return f"{_rel_phrase(relation(token_change, sol_change), name)} ({r.sgn(sol_change)})"


def vs_sol_both(c24: float, s24: float, c7: float, s7: float) -> str:
    """Today and the week against SOL in one clause, without repeating the relation:
    "in line with SOL both today (−8.6%) and over the week (−8.1%)", "1.2 points behind SOL
    today (−8.4%) and 3.0 points behind over the week (−0.9%)", or a contrast joined by "but"."""
    day, week = relation(c24, s24), relation(c7, s7)
    if day[0] == week[0] == "in line":
        return f"in line with SOL both today ({r.sgn(s24)}) and over the week ({r.sgn(s7)})"
    if day[0] == week[0]:
        side = "behind" if day[0] == "behind" else "ahead"
        return (
            f"{_rel_phrase(day, 'SOL')} today ({r.sgn(s24)}) and {r.p1(week[1])} points "
            f"{side} over the week ({r.sgn(s7)})"
        )
    return (
        f"{_rel_phrase(day, 'SOL')} today ({r.sgn(s24)}) but {_rel_phrase(week, 'it')} "
        f"over the week ({r.sgn(s7)})"
    )


# -- context ---------------------------------------------------------------------------------


def _tokens(n: int, subset: str = "") -> str:
    """ "tracked tokens", or "tracked tokens with Solana DEX data" when the count is a subset."""
    base = f"tracked {r.plural(n, 'token', 'tokens')}"
    return f"{base} {subset}" if subset else base


def change_line(
    value: float | None,
    others: Sequence[float],
    *,
    population: int | None = None,
    subset: str = "",
) -> ContextLine | None:
    """Where ``value`` sits among ``others`` (the token excluded). ``population`` is the page's
    one N; when fewer tokens have the metric, ``subset`` names them ("with a 24h change")."""
    if value is None or not others:
        return None
    n = len(others)
    of = n + 1
    sub = subset if population is not None and of != population else ""
    above = sum(1 for v in others if v > value)
    below = sum(1 for v in others if v < value)
    tail = f" {sub}" if sub else ""
    # Beyond every other token (strictly): "more than 57 of 57" reads as a count, not a rank.
    every = f"any other tracked token{tail} ({n} {r.plural(n, 'other', 'others')})"
    if value < 0:
        if above == n:
            text = f"Fell more than {every}"
        elif below == n:
            text = f"Fell less than {every}"
        else:
            text = f"Fell more than {above} of {n} other {_tokens(n, sub)}"
    elif value > 0:
        if below == n:
            text = f"Rose more than {every}"
        elif above == n:
            text = f"Rose less than {every}"
        else:
            text = f"Rose more than {below} of {n} other {_tokens(n, sub)}"
    else:
        text = f"Unchanged, while {above} of {n} other {_tokens(n, sub)} rose"
    return ContextLine(text=text, rank=above + 1, of=of)


def rank_line(
    value: float | None,
    others: Sequence[float],
    template: Callable[[str, int, str], str],
    *,
    first: str,
    last: str,
    population: int | None = None,
    subset: str = "",
) -> ContextLine | None:
    """Rank of ``value`` (largest first) among ``others`` plus the token itself. At either end
    ``first``/``last`` replace the ordinal ("Largest of 61", not "1st largest of 61"). When
    fewer tokens than ``population`` have the metric, ``subset`` names them."""
    if value is None or not others:
        return None
    rank = sum(1 for v in others if v > value) + 1
    of = len(others) + 1
    sub = subset if population is not None and of != population else ""
    if rank == 1:
        text = f"{first} of {of} {_tokens(of, sub)}"
    elif rank == of:
        text = f"{last} of {of} {_tokens(of, sub)}"
    else:
        text = template(r.ordinal(rank), of, _tokens(of, sub))
    return ContextLine(text=text, rank=rank, of=of)


def _values(rows: Sequence[TokenRow], get: Callable[[TokenRow], float | None]) -> list[float]:
    return [v for v in (get(row) for row in rows) if v is not None]


def _m(field: str) -> Callable[[TokenRow], float | None]:
    return lambda row: r.ok(getattr(row.market, field)) if row.market is not None else None


def _dex_volume(row: TokenRow) -> float | None:
    return r.ok(row.onchain.volume_24h_usd) if row.onchain is not None else None


def top_pool_volume_share(
    liquidity: LiquiditySummary | None, onchain: OnchainStats | None
) -> float | None:
    """The top pool's (by reserves) 24h volume as a share of the token's DEX volume across all
    pools, capped at 1: the figure the Top pool share card shows. Not the pools list's summed
    volume, which leaves out the long tail of pools and so overstates the share."""
    if liquidity is None or liquidity.top_pool is None or onchain is None:
        return None
    top, total = r.ok(liquidity.top_pool.volume_24h_usd), r.ok(onchain.volume_24h_usd)
    if top is None or total is None or total <= 0:
        return None
    return min(1.0, top / total)


def dex_volume_share(market: MarketQuote | None, onchain: OnchainStats | None) -> float | None:
    """Solana DEX volume (all pools) as a share of CoinGecko's all-market volume."""
    if market is None or onchain is None:
        return None
    total, dex = r.ok(market.volume_24h_usd), r.ok(onchain.volume_24h_usd)
    if total is None or dex is None or total <= 0:
        return None
    return dex / total


def token_context(
    *,
    mint: str,
    market: MarketQuote | None,
    onchain: OnchainStats | None,
    liquidity: LiquiditySummary | None,
    core_rows: Sequence[TokenRow],
    sol_mint: str,
    base_asset: bool = False,
) -> TokenContext:
    sol = next((row for row in core_rows if row.mint == sol_mint), None)
    sol_market = sol.market if sol is not None and mint != sol_mint else None
    ctx = TokenContext(
        sol_change_24h_pct=r.ok(sol_market.change_24h_pct) if sol_market else None,
        sol_change_7d_pct=r.ok(sol_market.change_7d_pct) if sol_market else None,
        top_pool_volume_share=None if base_asset else top_pool_volume_share(liquidity, onchain),
        dex_volume_share=None if base_asset else dex_volume_share(market, onchain),
    )
    if not any(row.mint == mint for row in core_rows):
        return ctx
    # One population for every line: the non-stablecoin tracked tokens (SOL included), the
    # token itself counted. A stablecoin's own page is outside it and gets no rank lines.
    pool = [
        row
        for row in core_rows
        if row.market is not None and (row.mint == sol_mint or r.stable_kind(row) is None)
    ]
    own = next(row for row in core_rows if row.mint == mint)
    ctx.tracked = True
    if mint != sol_mint and r.stable_kind(own) is not None:
        ctx.population = len(pool)
        return ctx
    others = [row for row in pool if row.mint != mint]
    n = len(others) + 1
    ctx.population = n
    m = market
    ctx.change_24h = change_line(
        r.ok(m.change_24h_pct) if m else None,
        _values(others, _m("change_24h_pct")),
        population=n,
        subset="with a 24h change",
    )
    ctx.market_cap = rank_line(
        r.ok(m.market_cap_usd) if m else None,
        _values(others, _m("market_cap_usd")),
        lambda o, c, t: f"{o} largest of {c} {t}",
        first="Largest",
        last="Smallest",
        population=n,
        subset="with a market cap",
    )
    ctx.volume_24h = rank_line(
        r.ok(m.volume_24h_usd) if m else None,
        _values(others, _m("volume_24h_usd")),
        lambda o, c, t: f"{o} most traded of {c} {t}",
        first="Most traded",
        last="Least traded",
        population=n,
        subset="with a 24h volume",
    )
    if not base_asset:
        ctx.dex_volume_24h = rank_line(
            r.ok(onchain.volume_24h_usd) if onchain else None,
            _values(others, _dex_volume),
            lambda o, c, t: f"{o} by DEX volume of {c} {t}",
            first="Highest DEX volume",
            last="Lowest DEX volume",
            population=n,
            subset="with Solana DEX data",
        )
    return ctx


# -- the read --------------------------------------------------------------------------------


def _price_sentence(symbol: str, market: MarketQuote | None, ctx: TokenContext) -> Statement | None:
    if market is None:
        return None
    c24, c7 = r.ok(market.change_24h_pct), r.ok(market.change_7d_pct)
    if c24 is None:
        return None
    refs = ["change_24h_pct"]
    text = f"{symbol} is {_move(c24)} today"
    if c7 is not None:
        text += f" and {_move(c7)} over 7 days"
        refs.append("change_7d_pct")
    s24, s7 = ctx.sol_change_24h_pct, ctx.sol_change_7d_pct
    if s24 is not None:
        refs.append("sol_change_24h_pct")
        if c7 is not None and s7 is not None:
            text += f": {vs_sol_both(c24, s24, c7, s7)}"
            refs.append("sol_change_7d_pct")
        else:
            rel = relation(c24, s24)
            text += f": {_rel_phrase(rel, 'SOL')} today ({r.sgn(s24)})"
    return Statement(kind="fact", text=text + ".", refs=refs)


def _volume_sentence(
    market: MarketQuote | None, indicators: Mapping[str, Metric]
) -> Statement | None:
    metric = indicators.get("volume_vs_median")
    v = r.ok(metric.value) if metric is not None else None
    if v is None:
        return None
    refs = ["volume_vs_median"]
    c24 = r.ok(market.change_24h_pct) if market is not None else None
    tail = ""
    if c24 is not None and abs(c24) >= r.TOKEN_BIG_MOVE_PCT and v < r.VOL_BUSIER:
        tail = f", even with {r.with_article(r.p1(c24) + '%')} price move"
        refs.append("change_24h_pct")
    text = f"Trading volume is {r.times(1.0 + v)} its median day: {r.vol_band(v)}{tail}."
    return Statement(kind="analysis", text=text, refs=refs)


def _pool_sentence(liquidity: LiquiditySummary | None, ctx: TokenContext) -> Statement | None:
    if liquidity is None or liquidity.top_pool is None:
        return None
    share, vol_share = r.ok(liquidity.top_pool_share), ctx.top_pool_volume_share
    if share is None or vol_share is None:
        return None
    top = liquidity.top_pool
    dex = r.dex_name(top.dex)
    where = f"{top.name} on {dex}" if top.name and dex else (top.name or "the top pool")
    refs = ["top_pool_share", "top_pool_volume_share"]
    if liquidity.pool_count == 1:
        text = f"All on-chain liquidity and DEX volume sit in one pool, {where}."
        return Statement(kind="analysis", text=text, refs=refs)
    gap = r.diff(vol_share, share)
    if gap < -r.POOL_SHARE_GAP:
        clause = (
            f"but it handled only {pct(vol_share)} of DEX volume, so trading is spread across pools"
        )
    elif gap > r.POOL_SHARE_GAP:
        clause = f"and it handled {pct(vol_share)} of DEX volume, so most trading runs through it"
    else:
        clause = f"and a similar {pct(vol_share)} of DEX volume"
    text = f"{pct(share)} of on-chain liquidity sits in one pool, {where}, {clause}."
    return Statement(kind="analysis", text=text, refs=refs)


def _dex_sentence(symbol: str, ctx: TokenContext) -> Statement | None:
    share = ctx.dex_volume_share
    if share is None:
        return None
    refs = ["dex_volume_share", "volume_24h_usd", "onchain_volume_24h_usd"]
    if share > 1.0:
        text = (
            f"Solana DEX volume for {symbol} was larger than CoinGecko's all-market volume, "
            "so the two sources do not line up for this token."
        )
    elif share < r.DEX_SHARE_LOW:
        text = (
            f"Only {pct(share)} of {symbol}'s 24h volume ran through Solana DEX pools; the "
            "rest traded on other markets CoinGecko tracks."
        )
    elif share < r.DEX_SHARE_MID:
        text = f"About {pct(share)} of {symbol}'s 24h volume ran through Solana DEX pools."
    else:
        text = f"Most of {symbol}'s 24h volume, {pct(share)}, ran through Solana DEX pools."
    return Statement(kind="analysis", text=text, refs=refs)


def token_read(
    *,
    symbol: str,
    market: MarketQuote | None,
    indicators: Mapping[str, Metric],
    liquidity: LiquiditySummary | None,
    context: TokenContext,
) -> list[Statement]:
    """Up to four sentences; one whose inputs are missing is left out."""
    candidates = (
        _price_sentence(symbol, market, context),
        _volume_sentence(market, indicators),
        _pool_sentence(liquidity, context),
        _dex_sentence(symbol, context),
    )
    return [s for s in candidates if s is not None]
