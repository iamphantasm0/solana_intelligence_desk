"""Overview insights: every sentence, state and flag on the overview, computed from ONE snapshot
of the tracked rows (SOL's change included) and the trending pools. Pure: no I/O, no clock.

Population: tracked rows with market data, minus stablecoins unless they are included. Movement
counts (headline, breadth, SOL comparison, gain/loss cards) use the population's tokens other
than SOL that have a 24h change; volume, unusual activity and liquidity use the same tokens
(SOL excluded from every count: it is the base asset and is shown separately).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from app.analytics.metrics import is_unusual
from app.domain.schemas import (
    BreadthTile,
    CardTakeaway,
    ConcentrationTile,
    Glance,
    InsightPopulation,
    LiquidityRow,
    LiquidityTile,
    MoneyInsight,
    MoneyRow,
    MultipleRow,
    OverviewInsights,
    PoolInsightRow,
    PoolRow,
    PoolsInsight,
    ShareRow,
    SolGroupId,
    SolRelative,
    SolRelativeGroup,
    SolRelativeRow,
    StablecoinMode,
    Statement,
    TokenRow,
    UnusualInsight,
    UnusualRow,
    UnusualTile,
)
from app.insights import rules as r
from app.reports.narrative import fmt_fraction_pct, fmt_usd

# -- row accessors ---------------------------------------------------------------------------


def _chg(row: TokenRow) -> float | None:
    return r.ok(row.market.change_24h_pct) if row.market else None


def _vol(row: TokenRow) -> float | None:
    return r.ok(row.market.volume_24h_usd) if row.market else None


def _liq(row: TokenRow) -> float | None:
    return r.ok(row.onchain.liquidity_usd) if row.onchain else None


def _vvm(row: TokenRow) -> float | None:
    m = row.indicators.get("volume_vs_median")
    return r.ok(m.value) if m is not None else None


def _basis_volume(row: TokenRow) -> float | None:
    """The volume ``volume_vs_median`` compares: aggregate when listed, else the top pool's."""
    if row.coingecko_id:
        return _vol(row)
    pool = row.onchain.top_pool if row.onchain else None
    return r.ok(pool.volume_24h_usd) if pool else None


def _complete(row: TokenRow) -> bool:
    vol = _vol(row)
    return _chg(row) is not None and vol is not None and vol > 0


def _fact(text: str) -> Statement:
    return Statement(kind="fact", text=text)


def _analysis(text: str) -> Statement:
    return Statement(kind="analysis", text=text)


# -- population ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Population:
    mode: StablecoinMode
    tracked: int
    stablecoins: int
    excluded: int
    tokens: list[TokenRow]  # includes SOL's row, but every displayed count excludes SOL
    incomplete: int  # non-SOL tokens left out for lacking a 24h change or a volume
    movers: list[tuple[TokenRow, float]]  # (row, 24h change), SOL excluded
    sol: TokenRow | None
    sol_change: float | None

    @property
    def label(self) -> str:
        n = len(self.movers)
        base = f"{n} tracked {r.plural(n, 'token', 'tokens')} besides SOL"
        if self.mode == "include":
            text = f"{base}, stable-value tokens included"
        elif self.excluded == 0:
            text = f"{base}, stable-value tokens excluded"
        else:
            word = r.plural(self.excluded, "stable-value token", "stable-value tokens")
            text = f"{base}, {self.excluded} {word} excluded"
        if self.incomplete:
            text += f"; {self.incomplete} more without a 24h change or volume left out"
        return text


def population(rows: Sequence[TokenRow], sol_mint: str, mode: StablecoinMode) -> Population:
    with_market = [row for row in rows if row.market is not None]
    sol = next((row for row in with_market if row.mint == sol_mint), None)
    stable = {row.mint for row in with_market if row.mint != sol_mint and r.stable_kind(row)}
    wanted = with_market if mode == "include" else [t for t in with_market if t.mint not in stable]
    # One base for every tile: a token counts only when its 24h change and volume are known
    # (SOL is never counted). Otherwise breadth, concentration, liquidity and unusual volume
    # would each quote a different total (56, 57, 60 ...) for the same market. Tokens lacking a
    # liquidity or volume-baseline reading stay in the base and count as having no such reading.
    tokens = [t for t in wanted if t.mint == sol_mint or _complete(t)]
    movers = [(row, c) for row in tokens if row.mint != sol_mint and (c := _chg(row)) is not None]
    return Population(
        mode=mode,
        tracked=len(with_market),
        stablecoins=len(stable),
        excluded=0 if mode == "include" else len(stable),
        tokens=tokens,
        incomplete=len(wanted) - len(tokens),
        movers=movers,
        sol=sol,
        sol_change=_chg(sol) if sol is not None else None,
    )


def _population_model(pop: Population) -> InsightPopulation:
    return InsightPopulation(
        stablecoins=pop.mode,
        tracked_tokens=pop.tracked,
        stablecoins_detected=pop.stablecoins,
        stablecoins_excluded=pop.excluded,
        tokens=len(pop.movers),
        movers=len(pop.movers),
        label=pop.label,
    )


# -- breadth and headline --------------------------------------------------------------------


@dataclass(frozen=True)
class Breadth:
    up: int
    flat: int
    down: int
    n: int
    median: float | None


def breadth_counts(changes: Sequence[float]) -> Breadth:
    up = sum(1 for c in changes if c > r.FLAT_PCT)
    down = sum(1 for c in changes if c < -r.FLAT_PCT)
    n = len(changes)
    return Breadth(up, n - up - down, down, n, r.median(changes))


def breadth_state(b: Breadth) -> str:
    if b.n == 0:
        return "No price changes"
    su, sd = b.up / b.n, b.down / b.n
    if sd >= r.BROAD_SHARE:
        return "Broad decline"
    if su >= r.BROAD_SHARE:
        return "Broad rally"
    if sd >= r.MOST_SHARE:
        return "Most tokens fell"
    if su >= r.MOST_SHARE:
        return "Most tokens rose"
    return "Mixed day"


def breadth_tile(b: Breadth, sol_change: float | None) -> BreadthTile | None:
    if b.n == 0 or b.median is None:
        return None
    fell = b.down >= b.up
    compare = f"Median move {r.sgn(b.median)}"
    compare += f", against SOL at {r.sgn(sol_change)}." if sol_change is not None else "."
    return BreadthTile(
        state=breadth_state(b),
        figure=f"{b.down if fell else b.up} of {b.n}",
        figure_note=f"{'fell' if fell else 'rose'} more than {r.FLAT_PCT}%",
        comparison=compare,
        up=b.up,
        flat=b.flat,
        down=b.down,
        n=b.n,
        median_change_24h_pct=b.median,
        sol_change_24h_pct=sol_change,
    )


def headline(sol_change: float | None, b: Breadth) -> Statement | None:
    if sol_change is None:
        return None
    day = r.sol_day(sol_change)
    if day == "flat":
        text = f"SOL is little changed today ({r.sgn(sol_change)})."
        if b.n:
            text += (
                f" {b.up} of {b.n} tracked tokens rose more than {r.FLAT_PCT}% and {b.down} "
                f"fell more than {r.FLAT_PCT}%."
            )
        return _fact(text)
    verb, moved = ("down", "fell") if day == "down" else ("up", "rose")
    n = b.down if day == "down" else b.up
    base = f"SOL is {verb} {r.p1(sol_change)}% today"
    if b.n == 0:
        return _fact(base + ".")
    if n >= b.n * r.HEADLINE_MAJORITY:
        return _fact(f"{base}, and {n} of {b.n} tracked tokens {moved} with it.")
    return _fact(f"{base}, but only {n} of {b.n} tracked tokens {moved}.")


# -- unusual activity ------------------------------------------------------------------------


@dataclass(frozen=True)
class Unusual:
    rows: list[UnusualRow]
    base: int  # the shared population: what "of N tokens" quotes
    measured: int = 0  # tokens that have a volume baseline; the market-wide share uses this
    sol_multiple: float | None = None  # SOL's multiple when it has a volume baseline
    sol_unusual: bool = False
    reference: float | None = None  # SOL's multiple, else the median multiple of the base
    market_wide: bool = False

    @property
    def n(self) -> int:
        return len(self.rows)

    @property
    def thin(self) -> int:
        return sum(1 for u in self.rows if u.thin_market)

    @property
    def standouts(self) -> list[UnusualRow]:
        return [x for x in self.rows if x.standout]


def join_and(items: Sequence[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return f"{', '.join(items[:-1])} and {items[-1]}"


def unusual_rows(tokens: Sequence[TokenRow], sol_mint: str = "") -> Unusual:
    """Unusual: ``volume_vs_median >= 1.0`` on at least $100K. Market-wide when at least 3 tokens
    are unusual and they are 40% of the base or include SOL; then a standout is a non-SOL token
    at least twice the reference multiple (SOL's, else the base's median). Thin only when
    liquidity is known."""
    # SOL is the base asset, reported separately: in no count, only its multiple is quoted.
    all_rows = [(t, v) for t in tokens if (v := _vvm(t)) is not None]
    sol = next(((t, v) for t, v in all_rows if t.mint == sol_mint), None)
    base_rows = [(t, v) for t, v in all_rows if t.mint != sol_mint]
    base = sum(1 for t in tokens if t.mint != sol_mint)
    measured = len(base_rows)
    flagged = [(t, v) for t, v in base_rows if is_unusual(v, _basis_volume(t))]
    flagged.sort(key=lambda p: p[1], reverse=True)
    sol_multiple = 1.0 + sol[1] if sol is not None else None
    sol_unusual = sol is not None and is_unusual(sol[1], _basis_volume(sol[0]))
    market_wide = len(flagged) >= r.SURGE_MIN_TOKENS and (
        len(flagged) / measured >= r.SURGE_SHARE or sol_unusual
    )
    reference = (
        sol_multiple if sol_multiple is not None else r.median(1.0 + v for _, v in base_rows)
    )

    def standout(t: TokenRow, multiple: float) -> bool:
        return (
            market_wide
            and t.mint != sol_mint
            and reference is not None
            and reference > 0
            and multiple >= r.STANDOUT_FACTOR * reference
        )

    def thin(t: TokenRow) -> bool:
        liq = _liq(t)
        return t.mint != sol_mint and liq is not None and liq < r.THIN_LIQUIDITY_USD

    rows = [
        UnusualRow(
            mint=t.mint,
            symbol=t.symbol,
            name=t.name,
            image_url=t.image_url,
            multiple=1.0 + v,
            volume_vs_median=v,
            volume_24h_usd=_basis_volume(t),
            change_24h_pct=_chg(t),
            liquidity_usd=_liq(t),
            thin_market=thin(t),
            stablecoin=r.stable_kind(t) if t.mint != sol_mint else None,
            standout=standout(t, 1.0 + v),
        )
        for t, v in flagged
    ]
    return Unusual(rows, base, measured, sol_multiple, sol_unusual, reference, market_wide)


def surge_sentence(u: Unusual, *, daily: bool = False) -> str:
    usual = "usual daily volume" if daily else "usual volume"
    text = (
        f"Volume surged across the market: {u.n} of {u.base} tokens traded at least twice "
        f"their {usual}"
    )
    if u.sol_multiple is not None:
        return f"{text}; SOL was at {r.times(u.sol_multiple)}."
    return f"{text}."


def standouts_sentence(u: Unusual) -> str:
    named = u.standouts[: r.STANDOUTS_NAMED]
    if not named:
        return "No token stood far above the rest."
    ref = "SOL's multiple" if u.sol_multiple is not None else "the typical multiple"
    names = join_and([f"{x.symbol} ({r.times(x.multiple)})" for x in named])
    more = len(u.standouts) - len(named)
    tail = f", and {more} more" if more else ""
    return f"Standing out even so, at least twice {ref}: {names}{tail}."


def _thin_sentence(u: Unusual) -> str:
    if u.thin:
        if u.n == 1:
            return "It has under $250K of on-chain liquidity, so a few large trades can move it."
        return (
            f"{r.cap_word(u.thin)} of them {r.plural(u.thin, 'has', 'have')} under $250K of "
            f"on-chain liquidity, so a few large trades can move {r.plural(u.thin, 'it', 'them')}."
        )
    return ""


def unusual_answer(u: Unusual) -> str:
    if u.n == 0:
        return "No tracked token traded at twice its usual volume."
    if u.market_wide:
        parts = [surge_sentence(u), standouts_sentence(u), _thin_sentence(u)]
        return " ".join(p for p in parts if p)
    text = (
        f"{u.n} {r.plural(u.n, 'token', 'tokens')} traded at least twice "
        f"{r.plural(u.n, 'its', 'their')} usual volume."
    )
    if u.thin:
        return f"{text} {_thin_sentence(u)}"
    if u.n == 1:
        if u.rows[0].liquidity_usd is None:
            return text + " Its on-chain liquidity is not reported."
        return text + " It has at least $250K of on-chain liquidity."
    return text + " None of them has under $250K of on-chain liquidity."


def unusual_tile(u: Unusual) -> UnusualTile | None:
    if u.measured == 0:
        return None
    caveat: str | None = None
    if u.n == 0:
        state = "Volume near normal everywhere"
        compare = "No token reached twice its median day."
    else:
        lead = u.rows[0]
        if u.market_wide:
            state = "Volume surged across the market"
            compare = f"{lead.symbol} leads at {r.times(lead.multiple)}"
            compare += (
                f", against SOL at {r.times(u.sol_multiple)}."
                if u.sol_multiple is not None and lead.symbol != "SOL"
                else " its median day."
            )
        else:
            state = f"{u.n} {r.plural(u.n, 'token', 'tokens')} trading far above normal"
            compare = f"{lead.symbol} leads at {r.times(lead.multiple)} its median day."
        if u.thin:
            caveat = (
                f"{u.thin} of {u.n} {r.plural(u.thin, 'trades', 'trade')} on thin on-chain "
                "liquidity, under $250K."
            )
    return UnusualTile(
        state=state,
        figure=str(u.n),
        figure_note=f"of {u.base} {r.plural(u.base, 'token', 'tokens')} at 2× normal or more",
        comparison=compare,
        caveat=caveat,
        n=u.n,
        base=u.base,
        thin=u.thin,
        bars=[
            MultipleRow(
                mint=x.mint, symbol=x.symbol, multiple=x.multiple, thin_market=x.thin_market
            )
            for x in u.rows[: r.UNUSUAL_BARS]
        ],
        market_wide=u.market_wide,
    )


def subline(b: Breadth, u: Unusual) -> Statement | None:
    """Median move and the unusual-volume count. The population is stated by its own label."""
    parts: list[str] = []
    if b.median is not None:
        parts.append(f"Median move {r.sgn(b.median)}.")
    if u.measured:
        stable = sum(1 for x in u.rows if x.stablecoin)
        if u.n == 0:
            parts.append("No token traded at twice its usual daily volume.")
        elif u.market_wide:
            parts.append(surge_sentence(u, daily=True))
        else:
            text = (
                f"{u.n} {r.plural(u.n, 'token', 'tokens')} traded at least twice "
                f"{r.plural(u.n, 'its', 'their')} usual daily volume"
            )
            if stable and u.n == 1:
                text += ", a stable-value token"
            elif stable == 1:
                text += ", one of them a stable-value token"
            elif stable:
                text += f", {r.word(stable)} of them stable-value tokens"
            parts.append(text + ".")
    return _fact(" ".join(parts)) if parts else None


# -- concentration ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Concentration:
    rows: list[tuple[TokenRow, float, float]]  # (row, volume, share), largest first
    total: float

    @property
    def n(self) -> int:
        return len(self.rows)

    @property
    def top5(self) -> float:
        return sum(s for _, _, s in self.rows[: r.GLANCE_TOP])


def concentration_rows(tokens: Sequence[TokenRow]) -> Concentration:
    vols = [(t, v) for t in tokens if (v := _vol(t)) is not None and v > 0]
    vols.sort(key=lambda p: p[1], reverse=True)
    total = sum(v for _, v in vols)
    return Concentration([(t, v, v / total) for t, v in vols], total)


def concentration_state(top5: float) -> str:
    if top5 >= r.CONCENTRATED_TOP5:
        return "Trading concentrated"
    if top5 >= r.FAIRLY_CONCENTRATED_TOP5:
        return "Trading fairly concentrated"
    return "Trading spread out"


def whole_pcts(lead: float, top: float) -> tuple[int, int, int]:
    """(lead, next, rest) whole percentages that add up to 100: the lead's share, the rest of
    the top group, and everything after it."""
    lead_p, top_p = round(lead * 100), round(top * 100)
    return lead_p, top_p - lead_p, 100 - top_p


def lead_phrase(symbol: str, share: float, pct: str, what: str = "") -> str:
    """ "X alone took 58%" from 40%; below that "X took the largest share, 30%"."""
    if share >= r.ALONE_SHARE:
        return f"{symbol} alone took {pct}{what}"
    return f"{symbol} took the largest share{what}, {pct}"


def concentration_compare(c: Concentration) -> str:
    lead, _, share = c.rows[0]
    if c.n == 1:
        return f"{lead.symbol} took all of the 24h volume."
    shown = min(r.GLANCE_TOP, c.n)
    lead_p, next_p, rest_p = whole_pcts(share, c.top5)
    head = lead_phrase(lead.symbol, share, f"{lead_p}%")
    if c.n <= r.GLANCE_TOP:
        k = c.n - 1
        return f"{head}; the remaining {k} {r.plural(k, 'token', 'tokens')} took {100 - lead_p}%."
    rest = c.n - shown
    return (
        f"{head}; the next {r.word(shown - 1)} took {next_p}%, and the remaining {rest} "
        f"{r.plural(rest, 'token', 'tokens')} shared {rest_p}%."
    )


def concentration_tile(c: Concentration) -> ConcentrationTile | None:
    if c.n == 0:
        return None
    shown = min(r.GLANCE_TOP, c.n)
    other = c.n - shown
    return ConcentrationTile(
        state=concentration_state(c.top5),
        figure=fmt_fraction_pct(c.top5),
        figure_note=f"of 24h volume in {shown} {r.plural(shown, 'token', 'tokens')}",
        comparison=concentration_compare(c),
        n=c.n,
        total_volume_usd=c.total,
        top5_share=c.top5,
        top=[ShareRow(mint=t.mint, symbol=t.symbol, share=s) for t, _, s in c.rows[:shown]],
        other_count=other,
        other_share=max(0.0, 1.0 - c.top5),
    )


def money(c: Concentration, sol_mint: str = "") -> MoneyInsight | None:
    if c.n == 0:
        return None
    lead, _, share = c.rows[0]
    lead_p, _, _ = whole_pcts(share, c.top5)
    others = sum(1 for t, _, _ in c.rows if t.mint != sol_mint)
    if others == c.n:
        across = f"across the {c.n} {r.plural(c.n, 'token', 'tokens')} with reported volume"
    else:
        word = r.plural(others, "token", "tokens")
        across = f"across SOL and {others} other {word} with reported volume"
    sep = " " if share >= r.ALONE_SHARE else ", "
    text = f"{lead_phrase(lead.symbol, share, f'{lead_p}%', ' of 24h volume')}{sep}{across}"
    text += f", and the top five took {round(c.top5 * 100)}%." if c.n > r.GLANCE_TOP else "."
    return MoneyInsight(
        answer=_analysis(text),
        n=c.n,
        total_volume_usd=c.total,
        rows=[
            MoneyRow(
                mint=t.mint,
                symbol=t.symbol,
                name=t.name,
                image_url=t.image_url,
                volume_share=s,
                volume_24h_usd=v,
                change_24h_pct=_chg(t),
                volume_vs_median=_vvm(t),
                liquidity_usd=_liq(t),
            )
            for t, v, s in c.rows[: r.MONEY_ROWS]
        ],
    )


# -- liquidity -------------------------------------------------------------------------------


def liquidity_tile(tokens: Sequence[TokenRow], sol_mint: str = "") -> LiquidityTile | None:
    tokens = [t for t in tokens if t.mint != sol_mint]  # SOL is shown separately
    liq = [(t, v) for t in tokens if (v := _liq(t)) is not None and v > 0]
    liq.sort(key=lambda p: p[1], reverse=True)
    n = len(liq)
    if n == 0:
        return None
    deep = sum(1 for _, v in liq if v > r.DEEP_LIQUIDITY_USD)
    med = r.median(v for _, v in liq)
    if deep / n < r.DEEP_MAJORITY:
        state = (
            "Liquidity thin across all tokens"
            if deep == 0
            else f"Liquidity thin outside the top {deep}"
        )
    else:
        state = "Liquidity deep across most tokens"
    return LiquidityTile(
        state=state,
        figure=fmt_usd(med),
        figure_note="median on-chain liquidity",
        comparison=(
            f"{deep} of {len(tokens)} {r.plural(len(tokens), 'token', 'tokens')} "
            f"{r.plural(deep, 'has', 'have')} "
            "more than $1M in Solana DEX pools."
        ),
        n=n,
        deep=deep,
        no_data=len(tokens) - n,
        median_usd=med,
        deep_threshold_usd=r.DEEP_LIQUIDITY_USD,
        rows=[LiquidityRow(mint=t.mint, symbol=t.symbol, liquidity_usd=v) for t, v in liq],
    )


# -- SOL comparison --------------------------------------------------------------------------

_GROUP_LABELS: dict[str, dict[SolGroupId, str]] = {
    "down": {
        "below": "Fell further than SOL",
        "with": "Moved with SOL",
        "above": "Held up better than SOL",
    },
    "up": {"below": "Lagged SOL", "with": "Moved with SOL", "above": "Rose more than SOL"},
    "flat": {
        "below": "Underperformed SOL",
        "with": "Moved with SOL",
        "above": "Outperformed SOL",
    },
}
_ANSWER_TAIL = {
    "down": "{above} held up better and {below} fell further",
    "up": "{above} rose more than SOL and {below} lagged it",
    "flat": "{above} outperformed SOL and {below} underperformed it",
}


def sol_group(rel: float) -> SolGroupId:
    if rel > r.WITH_SOL_PTS:
        return "above"
    if rel < -r.WITH_SOL_PTS:
        return "below"
    return "with"


def follow_lead(with_share: float) -> str:
    if with_share >= r.FOLLOW_MOSTLY:
        return "Mostly, yes."
    if with_share >= r.FOLLOW_PARTLY:
        return "Partly."
    return "Mostly not."


def sol_relative(pop: Population) -> SolRelative | None:
    s = pop.sol_change
    if s is None or not pop.movers:
        return None
    rows: list[SolRelativeRow] = []
    volume: dict[str, float] = {}
    for row, c in pop.movers:
        rel = r.diff(c, s)
        rows.append(
            SolRelativeRow(
                mint=row.mint,
                symbol=row.symbol,
                change_24h_pct=c,
                rel_pts=rel,
                group=sol_group(rel),
            )
        )
        volume[row.mint] = _vol(row) or -1.0
    by: dict[SolGroupId, list[SolRelativeRow]] = {"below": [], "with": [], "above": []}
    for x in rows:
        by[x.group].append(x)
    by["below"].sort(key=lambda x: x.rel_pts)
    by["above"].sort(key=lambda x: x.rel_pts, reverse=True)
    by["with"].sort(key=lambda x: volume[x.mint], reverse=True)
    n = len(rows)
    day = r.sol_day(s)
    lead = follow_lead(len(by["with"]) / n)
    pts = f"{r.WITH_SOL_PTS:g}"
    tail = _ANSWER_TAIL[day].format(above=len(by["above"]), below=len(by["below"]))
    answer = f"{lead} {len(by['with'])} of {n} tokens moved within {pts} points of SOL, {tail}."
    notes: dict[SolGroupId, str] = {
        "below": f"more than {pts} pts below",
        "with": f"within {pts} pts, by volume",
        "above": f"more than {pts} pts above",
    }
    groups = [
        SolRelativeGroup(
            id=g,
            label=_GROUP_LABELS[day][g],
            note=notes[g],
            count=len(by[g]),
            top=by[g][: r.GROUP_TOP],
            more=max(0, len(by[g]) - r.GROUP_TOP),
        )
        for g in ("below", "with", "above")
    ]
    return SolRelative(
        lead=lead,
        answer=_analysis(answer),
        day=day,
        sol_change_24h_pct=s,
        band_pts=r.WITH_SOL_PTS,
        n=n,
        groups=groups,
        rows=rows,
    )


# -- trending pools --------------------------------------------------------------------------


def pool_rows(pools: Sequence[PoolRow], as_of: datetime | None) -> list[PoolInsightRow]:
    out: list[PoolInsightRow] = []
    for p in pools:
        age = (
            (as_of - p.created_at).total_seconds() / 86400.0
            if as_of is not None and p.created_at is not None
            else None
        )
        vol, res = r.ok(p.volume_24h_usd), r.ok(p.reserve_usd)
        turnover = vol / res if vol is not None and res is not None and res > 0 else None
        out.append(
            PoolInsightRow(
                address=p.address,
                name=p.name,
                dex=p.dex,
                volume_24h_usd=vol,
                reserve_usd=res,
                buys_24h=p.buys_24h,
                sells_24h=p.sells_24h,
                created_at=p.created_at,
                age_days=age,
                new_pool=age is not None and age <= r.NEW_POOL_DAYS,
                turnover=turnover,
                thin_pool=turnover is not None and turnover >= r.HOT_TURNOVER,
            )
        )
    out.sort(key=lambda x: -1.0 if x.volume_24h_usd is None else x.volume_24h_usd, reverse=True)
    return out


def pools_insight(pools: Sequence[PoolRow] | None, as_of: datetime | None) -> PoolsInsight | None:
    if not pools:
        return None
    rows = pool_rows(pools, as_of)
    n = len(rows)
    n_new = sum(1 for x in rows if x.new_pool)
    n_hot = sum(1 for x in rows if x.thin_pool)
    buys_led = sum(
        1
        for x in rows
        if x.buys_24h is not None and x.sells_24h is not None and x.buys_24h > x.sells_24h
    )
    top = rows[0]
    text = (
        f"{r.cap_word(n_new)} of the {n} opened in the last {r.NEW_POOL_DAYS:g} days, and "
        f"{r.word(n_hot)} traded at least {r.HOT_TURNOVER:g}× "
        f"{r.plural(n_hot, 'its', 'their')} own liquidity. {top.name or top.address} traded "
        "the most."
    )
    return PoolsInsight(
        answer=_analysis(text), n=n, n_new=n_new, n_hot=n_hot, buys_led=buys_led, rows=rows
    )


# -- card takeaways --------------------------------------------------------------------------


def sol_week(c24: float | None, c7: float | None) -> str | None:
    if c24 is None or c7 is None:
        return None
    if abs(c24) < r.SOL_WEEK_TODAY_PCT:
        return f"SOL is {r.direction(c7)} {r.p1(c7)}% over 7 days."
    denom = 1.0 + c24 / 100.0
    if denom <= 0:
        return None
    pre = ((1.0 + c7 / 100.0) / denom - 1.0) * 100.0
    today = "drop" if c24 < 0 else "rise"
    return f"SOL was {r.direction(pre)} {r.p1(pre)}% on the week before today's {today}."


def sol_volume(c24: float | None, vvm: float | None) -> str | None:
    if vvm is None:
        return None
    tail = ""
    if vvm >= r.VOL_BUSIER and c24 is not None:
        if c24 <= -r.VOL_PRICE_MOVE_PCT:
            tail = " as the price fell"
        elif c24 >= r.VOL_PRICE_MOVE_PCT:
            tail = " as the price rose"
    return f"Volume is {r.times(1.0 + vvm)} a usual day: {r.vol_band(vvm)}{tail}."


def cards(
    pop: Population,
    b: Breadth,
    u: Unusual,
    pools: PoolsInsight | None,
    liquidity: LiquidityTile | None,
) -> list[CardTakeaway]:
    out: list[CardTakeaway] = []
    sol = pop.sol
    if sol is not None and sol.market is not None:
        c24, c7 = r.ok(sol.market.change_24h_pct), r.ok(sol.market.change_7d_pct)
        if (text := sol_week(c24, c7)) is not None:
            out.append(CardTakeaway(id="sol_price", statement=_analysis(text)))
        if (text := sol_volume(c24, _vvm(sol))) is not None:
            out.append(CardTakeaway(id="sol_volume", statement=_analysis(text)))
    if b.median is not None:
        med = r.sgn(b.median)
        if pop.mode == "include":
            text = f"Including stable-value tokens, the median token moved {med}."
        elif pop.excluded:
            kind = r.plural(pop.excluded, "stable-value token", "stable-value tokens")
            text = f"Without the {pop.excluded} {kind} near 0%, the median token moved {med}."
        else:
            text = f"The median tracked token moved {med}."
        out.append(CardTakeaway(id="change_24h", statement=_analysis(text)))
    if u.measured:
        y = sum(1 for x in u.rows if x.stablecoin)
        lead_row = u.rows[0] if u.rows else None
        if u.n == 0 or lead_row is None:
            text = "No tracked token traded at twice its usual volume."
        elif u.market_wide:
            text = f"Volume surged across the market; {lead_row.symbol} leads at "
            text += f"{r.times(lead_row.multiple)}"
            text += (
                f", against SOL at {r.times(u.sol_multiple)}."
                if u.sol_multiple is not None and lead_row.symbol != "SOL"
                else "."
            )
        elif y:
            text = (
                f"{r.cap_word(y)} of these {u.n} {r.plural(y, 'is a', 'are')} stable-value "
                f"{r.plural(y, 'token', 'tokens')}."
            )
        else:
            text = f"{u.rows[0].symbol} leads at {r.times(u.rows[0].multiple)} its median day."
        out.append(CardTakeaway(id="unusual_volume", statement=_analysis(text)))
    if b.n:
        changes = [c for _, c in pop.movers]
        g = sum(1 for c in changes if c > r.BIG_GAIN_PCT)
        lo = sum(1 for c in changes if c < -r.BIG_LOSS_PCT)
        gain = (
            f"No tracked token gained more than {r.BIG_GAIN_PCT:g}% today."
            if g == 0
            else f"{g} of {b.n} tracked tokens gained more than {r.BIG_GAIN_PCT:g}% today."
        )
        loss = (
            f"No tracked token lost more than {r.BIG_LOSS_PCT:g}% today."
            if lo == 0
            else f"{lo} of {b.n} tracked tokens lost more than {r.BIG_LOSS_PCT:g}% today."
        )
        out.append(CardTakeaway(id="biggest_gain", statement=_fact(gain)))
        out.append(CardTakeaway(id="biggest_loss", statement=_fact(loss)))
    if pools is not None:
        out.append(
            CardTakeaway(
                id="trending_volume",
                statement=_fact(
                    f"{r.cap_word(pools.n_new)} of the {pools.n} trending pools opened in the "
                    f"last {r.NEW_POOL_DAYS:g} days."
                ),
            )
        )
        counted = [x for x in pools.rows if x.buys_24h is not None and x.sells_24h is not None]
        buys = sum(x.buys_24h or 0 for x in counted)
        sells = sum(x.sells_24h or 0 for x in counted)
        if sells > 0:
            ratio = buys / sells
            if ratio >= r.BUYS_LED_RATIO:
                lead = "Buys outnumbered sells"
            elif ratio <= r.SELLS_LED_RATIO:
                lead = "Sells outnumbered buys"
            else:
                lead = "Buys and sells were about even"
            out.append(
                CardTakeaway(
                    id="trending_buys_sells",
                    statement=_fact(f"{lead}; buys led in {pools.buys_led} of {pools.n} pools."),
                )
            )
    if liquidity is not None:
        total = sum(x.liquidity_usd for x in liquidity.rows)
        top = liquidity.rows[0]
        share = top.liquidity_usd / total
        pct = fmt_fraction_pct(share)
        text = (
            f"{top.symbol} alone holds {pct} of the DEX liquidity of tracked tokens."
            if share >= r.ALONE_SHARE
            else f"{top.symbol} holds the largest share, {pct}, of the DEX liquidity of tracked "
            "tokens."
        )
        out.append(CardTakeaway(id="dex_liquidity", statement=_fact(text)))
    return out


# -- entry point -----------------------------------------------------------------------------


def build_overview_insights(
    rows: Sequence[TokenRow],
    *,
    sol_mint: str,
    pools: Sequence[PoolRow] | None = None,
    pools_as_of: datetime | None = None,
    stablecoins: StablecoinMode = "exclude",
) -> OverviewInsights:
    pop = population(rows, sol_mint, stablecoins)
    b = breadth_counts([c for _, c in pop.movers])
    u = unusual_rows(pop.tokens, sol_mint)
    c = concentration_rows(pop.tokens)
    liq = liquidity_tile(pop.tokens, sol_mint)
    pools_ins = pools_insight(pools, pools_as_of)
    return OverviewInsights(
        population=_population_model(pop),
        headline=headline(pop.sol_change, b),
        subline=subline(b, u),
        glance=Glance(
            breadth=breadth_tile(b, pop.sol_change),
            concentration=concentration_tile(c),
            unusual=unusual_tile(u),
            liquidity=liq,
        ),
        sol_relative=sol_relative(pop),
        unusual=UnusualInsight(
            answer=_analysis(unusual_answer(u)),
            n=u.n,
            base=u.base,
            thin=u.thin,
            rows=u.rows,
            market_wide=u.market_wide,
            reference_multiple=u.reference,
        )
        if u.measured
        else None,
        money=money(c, sol_mint),
        pools=pools_ins,
        cards=cards(pop, b, u, pools_ins, liq),
    )
