"""Overview insight rules: exact values, boundaries, empty inputs, nulls and day wording."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.domain.schemas import (
    MarketQuote,
    Metric,
    OnchainStats,
    OverviewInsights,
    PoolRow,
    TokenRow,
)
from app.insights import overview as ov
from app.insights import rules as r
from app.reports.narrative import advice_words
from tests.support import WSOL, mint

M = "−"
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


def tr(
    i: int,
    symbol: str,
    change: float | None,
    *,
    vol: float | None = 1e6,
    liq: float | None = 500_000.0,
    vvm: float | None = None,
    price: float = 2.0,
    c7: float | None = 5.0,
    stable: bool | None = None,
    yld: bool | None = None,
    market: bool = True,
) -> TokenRow:
    m = mint(i) if i >= 0 else WSOL
    return TokenRow(
        mint=m,
        coingecko_id=f"id-{symbol.lower()}",
        symbol=symbol,
        name=symbol.title(),
        market=MarketQuote(
            coingecko_id=f"id-{symbol.lower()}",
            price_usd=price,
            volume_24h_usd=vol,
            change_24h_pct=change,
            change_7d_pct=c7,
        )
        if market
        else None,
        onchain=OnchainStats(liquidity_usd=liq) if liq is not None else None,
        indicators={"volume_vs_median": Metric(value=vvm)} if vvm is not None else {},
        is_stablecoin=stable,
        is_yield_stable=yld,
    )


def sol(change: float | None, *, c7: float | None = -3.0, vvm: float | None = None) -> TokenRow:
    return tr(-1, "SOL", change, vol=5e9, liq=None, vvm=vvm, price=140.0, c7=c7, stable=False)


def down_day() -> list[TokenRow]:
    return [
        sol(-8.4),
        tr(1, "AAA", -12.0),
        tr(2, "BBB", -6.4),  # exactly 2.0 points above SOL: moved with SOL
        tr(3, "CCC", -10.5),
        tr(4, "DDD", 1.0),
        tr(5, "EEE", -0.5),  # exactly -0.5: flat in breadth
        tr(6, "USDC", 0.01, price=1.0, c7=0.0, stable=True, yld=False),
    ]


def build(rows: list[TokenRow], **kw: Any) -> OverviewInsights:
    return ov.build_overview_insights(rows, sol_mint=WSOL, **kw)


def texts(ins: OverviewInsights) -> list[str]:
    out: list[str] = []

    def walk(v: Any) -> None:
        if isinstance(v, dict):
            for k, x in v.items():
                if isinstance(x, str) and k in {
                    "text", "state", "figure", "figure_note", "comparison", "caveat", "lead",
                    "label", "note",
                }:  # fmt: skip
                    out.append(x)
                else:
                    walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    walk(ins.model_dump())
    return out


# -- down day, stablecoins excluded ----------------------------------------------------------


def test_down_day_headline_breadth_and_sol_groups() -> None:
    ins = build(down_day())
    assert ins.population.label == "5 tracked tokens besides SOL, 1 stable-value token excluded"
    assert (ins.population.tracked_tokens, ins.population.tokens) == (7, 5)
    assert (ins.population.stablecoins_detected, ins.population.stablecoins_excluded) == (1, 1)
    assert ins.population.movers == 5
    assert ins.headline is not None
    assert ins.headline.text == "SOL is down 8.4% today, and 3 of 5 tracked tokens fell with it."
    b = ins.glance.breadth
    assert b is not None
    assert (b.up, b.flat, b.down, b.n) == (1, 1, 3, 5)
    assert b.state == "Most tokens fell"  # 3/5 = 0.6
    assert (b.figure, b.figure_note) == ("3 of 5", "fell more than 0.5%")
    assert b.comparison == f"Median move {M}6.4%, against SOL at {M}8.4%."
    s = ins.sol_relative
    assert s is not None
    assert s.day == "down" and s.n == 5 and s.sol_change_24h_pct == -8.4
    assert [g.id for g in s.groups] == ["below", "with", "above"]
    assert [g.label for g in s.groups] == [
        "Fell further than SOL",
        "Moved with SOL",
        "Held up better than SOL",
    ]
    assert [g.count for g in s.groups] == [2, 1, 2]
    assert [x.symbol for x in s.groups[0].top] == ["AAA", "CCC"]  # most negative first
    assert [x.symbol for x in s.groups[2].top] == ["DDD", "EEE"]  # most positive first
    bbb = next(x for x in s.rows if x.symbol == "BBB")
    assert bbb.rel_pts == 2.0 and bbb.group == "with"
    assert s.lead == "Mostly not."  # 1/5 = 0.2
    assert s.answer.kind == "analysis"
    assert s.answer.text == (
        "Mostly not. 1 of 5 tokens moved within 2 points of SOL, 2 held up better and "
        "2 fell further."
    )
    assert {x.symbol for x in s.rows} == {"AAA", "BBB", "CCC", "DDD", "EEE"}  # no SOL, no USDC


def test_include_stablecoins_uses_one_population_everywhere() -> None:
    ex, inc = build(down_day()), build(down_day(), stablecoins="include")
    assert inc.population.stablecoins == "include" and inc.population.stablecoins_excluded == 0
    assert inc.population.label == "6 tracked tokens besides SOL, stable-value tokens included"
    for ins in (ex, inc):
        n = ins.population.movers
        assert ins.glance.breadth is not None and ins.glance.breadth.n == n
        assert ins.sol_relative is not None and ins.sol_relative.n == n
        assert ins.headline is not None and f"of {n} tracked tokens" in ins.headline.text
        # the population is stated by its own label, not repeated in the subline
        assert ins.subline is not None and "tracked tokens" not in ins.subline.text
    assert inc.population.movers == ex.population.movers + 1
    # exactly half fell (3 of 6): still the "and ... with it" wording
    assert inc.headline is not None
    assert inc.headline.text == "SOL is down 8.4% today, and 3 of 6 tracked tokens fell with it."
    assert ex.glance.concentration is not None and inc.glance.concentration is not None
    assert inc.glance.concentration.n == ex.glance.concentration.n + 1


def test_headline_but_only_when_fewer_than_half_moved_with_sol() -> None:
    rows = [sol(-3.0), tr(1, "A", -1.0), tr(2, "B", 2.0), tr(3, "C", 3.0)]
    ins = build(rows)
    assert ins.headline is not None
    assert ins.headline.text == "SOL is down 3.0% today, but only 1 of 3 tracked tokens fell."


def test_up_day_wording() -> None:
    rows = [sol(4.0), tr(1, "A", 9.0), tr(2, "B", 4.5), tr(3, "C", -1.0), tr(4, "D", 7.0)]
    ins = build(rows)
    assert ins.headline is not None
    assert ins.headline.text == "SOL is up 4.0% today, and 3 of 4 tracked tokens rose with it."
    s = ins.sol_relative
    assert s is not None and s.day == "up"
    assert [g.label for g in s.groups] == ["Lagged SOL", "Moved with SOL", "Rose more than SOL"]
    assert s.answer.text == (
        "Mostly not. 1 of 4 tokens moved within 2 points of SOL, 2 rose more than SOL and "
        "1 lagged it."
    )  # only B is within the band: 1/4 = 0.25
    assert (
        ins.glance.breadth is not None and ins.glance.breadth.figure_note == "rose more than 0.5%"
    )


def test_flat_day_wording() -> None:
    rows = [sol(0.3), tr(1, "A", 3.0), tr(2, "B", -3.0), tr(3, "C", 0.4)]
    ins = build(rows)
    assert ins.headline is not None
    assert ins.headline.text == (
        "SOL is little changed today (+0.3%). 1 of 3 tracked tokens rose more than 0.5% and "
        "1 fell more than 0.5%."
    )
    s = ins.sol_relative
    assert s is not None and s.day == "flat"
    assert [g.label for g in s.groups] == [
        "Underperformed SOL",
        "Moved with SOL",
        "Outperformed SOL",
    ]
    assert "1 outperformed SOL and 1 underperformed it." in s.answer.text


@pytest.mark.parametrize(
    ("change", "day"), [(-0.5, "down"), (-0.49, "flat"), (0.49, "flat"), (0.5, "up"), (0.0, "flat")]
)
def test_sol_day_boundary(change: float, day: str) -> None:
    assert r.sol_day(change) == day


def test_follow_lead_boundaries() -> None:
    assert ov.follow_lead(0.6) == "Mostly, yes."
    assert ov.follow_lead(0.59) == "Partly."
    assert ov.follow_lead(0.3) == "Partly."
    assert ov.follow_lead(0.29) == "Mostly not."


@pytest.mark.parametrize(
    ("rel", "group"), [(2.0, "with"), (-2.0, "with"), (2.01, "above"), (-2.01, "below")]
)
def test_sol_group_boundaries(rel: float, group: str) -> None:
    assert ov.sol_group(rel) == group


def test_breadth_boundaries_and_states() -> None:
    b = ov.breadth_counts([0.5, -0.5, 0.51, -0.51, 0.0])
    assert (b.up, b.flat, b.down, b.n) == (1, 3, 1, 5)
    assert ov.breadth_state(ov.breadth_counts([-1.0] * 7 + [1.0] * 3)) == "Broad decline"  # 0.7
    assert ov.breadth_state(ov.breadth_counts([1.0] * 7 + [0.0] * 3)) == "Broad rally"
    assert ov.breadth_state(ov.breadth_counts([-1.0] * 11 + [1.0] * 9)) == "Most tokens fell"
    assert ov.breadth_state(ov.breadth_counts([1.0] * 11 + [0.0] * 9)) == "Most tokens rose"
    assert ov.breadth_state(ov.breadth_counts([1.0] * 5 + [-1.0] * 5)) == "Mixed day"
    assert ov.breadth_state(ov.breadth_counts([])) == "No price changes"


def test_subline_exact_and_yield_tokens_when_included() -> None:
    rows = [
        sol(-8.4),
        tr(1, "A", -5.0, vvm=1.5, vol=2e6),
        tr(2, "B", -1.0, vvm=0.2),
        tr(3, "USDY", 0.1, price=1.15, c7=0.3, vvm=3.0, vol=5e6, stable=True, yld=True),
    ]
    ex = build(rows)
    assert ex.subline is not None
    assert ex.subline.text == (
        f"Median move {M}3.0%. 1 token traded at least twice its usual daily volume."
    )
    inc = build(rows, stablecoins="include")
    assert inc.subline is not None
    assert inc.subline.text == (
        f"Median move {M}1.0%. 2 tokens traded at least twice their usual daily volume, one of "
        "them a stable-value token."
    )


# -- unusual activity ------------------------------------------------------------------------


def test_unusual_boundaries_and_thin_flag() -> None:
    rows = [
        sol(-1.0),
        tr(1, "EXACT", -1.0, vvm=1.0, vol=100_000.0, liq=250_000.0),  # flagged, not thin
        tr(2, "THIN", -1.0, vvm=2.5, vol=3e6, liq=249_999.0),  # flagged, thin
        tr(3, "NOLIQ", -1.0, vvm=1.2, vol=1e6, liq=None),  # liquidity not known: no thin flag
        tr(4, "LOWVOL", -1.0, vvm=5.0, vol=99_999.0),  # under the volume floor
        tr(5, "CALM", -1.0, vvm=0.99, vol=1e7),
        tr(6, "NOBASE", -1.0, vol=1e7),  # no baseline: not in the base
        *[tr(10 + i, f"Q{i}", -1.0, vvm=0.1) for i in range(3)],  # 3 of 8: not market-wide
    ]
    ins = build(rows)
    u = ins.unusual
    assert u is not None
    assert [x.symbol for x in u.rows] == ["THIN", "NOLIQ", "EXACT"]
    assert [x.thin_market for x in u.rows] == [True, False, False]
    assert (u.n, u.thin, u.base) == (3, 1, 9)  # 9 besides SOL; NOBASE has no baseline
    assert not u.market_wide
    assert u.rows[0].multiple == 3.5
    assert u.answer.text == (
        "3 tokens traded at least twice their usual volume. One of them has under $250K of "
        "on-chain liquidity, so a few large trades can move it."
    )
    t = ins.glance.unusual
    assert t is not None
    assert t.state == "3 tokens trading far above normal"
    assert (t.figure, t.figure_note) == ("3", "of 9 tokens at 2× normal or more")
    assert t.comparison == "THIN leads at 3.5× its median day."
    assert t.caveat == "1 of 3 trades on thin on-chain liquidity, under $250K."


def test_unusual_single_and_none() -> None:
    one = build([sol(-1.0), tr(1, "A", -1.0, vvm=1.0, vol=2e5, liq=1e6)])
    assert one.unusual is not None
    assert one.unusual.answer.text == (
        "1 token traded at least twice its usual volume. It has at least $250K of on-chain "
        "liquidity."
    )
    assert one.glance.unusual is not None
    assert one.glance.unusual.state == "1 token trading far above normal"
    assert one.glance.unusual.caveat is None  # a caveat only when a flagged token is thin
    none = build([sol(-1.0), tr(1, "A", -1.0, vvm=0.1)])
    assert none.unusual is not None and none.unusual.n == 0
    assert none.unusual.answer.text == "No tracked token traded at twice its usual volume."
    assert none.glance.unusual is not None
    assert none.glance.unusual.state == "Volume near normal everywhere"
    assert none.glance.unusual.caveat is None
    # no baselines at all: nothing to compare, so no tile and no answer
    pending = build([sol(-1.0), tr(1, "A", -1.0)])
    assert pending.unusual is None and pending.glance.unusual is None


# -- concentration and money -----------------------------------------------------------------


def test_concentration_exact_and_states() -> None:
    vols = [30.0, 10.0, 10.0, 5.0, 5.0, 20.0, 20.0]  # total 100, top five 30+20+20+10+10 = 90
    rows = [sol(-1.0)] + [tr(i + 1, f"T{i}", 1.0, vol=v) for i, v in enumerate(vols)]
    rows[0] = sol(-1.0)
    rows[0].market.volume_24h_usd = None  # type: ignore[union-attr]
    ins = build(rows)
    c = ins.glance.concentration
    assert c is not None
    assert c.n == 7 and c.total_volume_usd == 100.0
    assert c.top5_share == pytest.approx(0.9)
    assert c.state == "Trading concentrated"
    assert c.figure == "90%"
    assert c.comparison == (
        "T0 took the largest share, 30%; the next four took 60%, and the remaining 2 tokens "
        "shared 10%."
    )
    assert [x.symbol for x in c.top] == ["T0", "T5", "T6", "T1", "T2"]
    assert ins.money is not None
    assert ins.money.answer.text == (
        "T0 took the largest share of 24h volume, 30%, across the 7 tokens with reported "
        "volume, and the top five took 90%."
    )
    assert ins.money.rows[0].volume_share == pytest.approx(0.3)
    assert ov.concentration_state(0.6) == "Trading concentrated"
    assert ov.concentration_state(0.59) == "Trading fairly concentrated"
    assert ov.concentration_state(0.4) == "Trading fairly concentrated"
    assert ov.concentration_state(0.39) == "Trading spread out"


def test_concentration_five_or_fewer_tokens() -> None:
    ins = build([sol(-1.0), tr(1, "A", 1.0, vol=3.0), tr(2, "B", 1.0, vol=1.0)])
    c = ins.glance.concentration
    assert c is not None
    assert c.comparison == "SOL alone took 100%; the remaining 2 tokens took 0%."
    assert c.other_count == 0
    assert ins.money is not None
    assert ins.money.answer.text == (
        "SOL alone took 100% of 24h volume across SOL and 2 other tokens with reported volume."
    )


# -- liquidity -------------------------------------------------------------------------------


def test_liquidity_tile_boundaries() -> None:
    rows = [
        sol(-1.0),
        tr(1, "A", 1.0, liq=1_000_000.0),  # exactly $1M is not deep
        tr(2, "B", 1.0, liq=1_000_001.0),
        tr(3, "C", 1.0, liq=10_000.0),
        tr(4, "D", 1.0, liq=None),
    ]
    t = build(rows).glance.liquidity
    assert t is not None
    assert (t.n, t.deep, t.no_data) == (3, 1, 1)  # D has no liquidity; SOL is not counted
    assert t.state == "Liquidity thin outside the top 1"
    assert t.median_usd == 1_000_000.0 and t.figure == "$1.0M"
    assert t.comparison == "1 of 4 tokens has more than $1M in Solana DEX pools."
    assert [x.symbol for x in t.rows] == ["B", "A", "C"]
    none_deep = build([sol(1.0), tr(1, "A", 1.0, liq=5.0)]).glance.liquidity
    assert none_deep is not None and none_deep.state == "Liquidity thin across all tokens"
    half = build([sol(1.0), tr(1, "A", 1.0, liq=2e6), tr(2, "B", 1.0, liq=5.0)]).glance.liquidity
    assert half is not None and half.state == "Liquidity deep across most tokens"  # 1/2 = 0.5


# -- pools -----------------------------------------------------------------------------------


def pool(
    i: int,
    vol: float | None,
    res: float | None,
    *,
    age_days: float | None,
    buys: int | None = 10,
    sells: int | None = 10,
) -> PoolRow:
    return PoolRow(
        address=f"pool{i}",
        name=f"P{i} / SOL",
        dex="raydium",
        volume_24h_usd=vol,
        reserve_usd=res,
        buys_24h=buys,
        sells_24h=sells,
        created_at=NOW - timedelta(days=age_days) if age_days is not None else None,
    )


def test_pools_flags_and_answer() -> None:
    pools = [
        pool(1, 2_000.0, 100.0, age_days=7.0, buys=30, sells=10),  # exactly 7 days, 20x: both
        pool(2, 1_999.0, 100.0, age_days=7.01),  # 19.99x, older than 7 days
        pool(3, 5_000.0, 0.0, age_days=None, buys=5, sells=None),  # no reserves, no age
    ]
    p = ov.pools_insight(pools, NOW)
    assert p is not None
    assert [x.address for x in p.rows] == ["pool3", "pool1", "pool2"]  # by volume
    first = p.rows[1]
    assert first.new_pool and first.thin_pool and first.turnover == 20.0 and first.age_days == 7.0
    assert not p.rows[2].new_pool and not p.rows[2].thin_pool
    assert p.rows[0].turnover is None and p.rows[0].age_days is None and not p.rows[0].new_pool
    assert (p.n, p.n_new, p.n_hot, p.buys_led) == (3, 1, 1, 1)
    assert p.answer.text == (
        "One of the 3 opened in the last 7 days, and one traded at least 20× its own "
        "liquidity. P3 / SOL traded the most."
    )
    assert ov.pools_insight([], NOW) is None
    assert ov.pools_insight(None, NOW) is None


@pytest.mark.parametrize(
    ("buys", "sells", "text"),
    [
        (110, 100, "Buys outnumbered sells; buys led in 1 of 1 pools."),
        (109, 100, "Buys and sells were about even; buys led in 1 of 1 pools."),
        (91, 100, "Sells outnumbered buys; buys led in 0 of 1 pools."),
        (92, 100, "Buys and sells were about even; buys led in 0 of 1 pools."),
    ],
)
def test_buys_sells_card_boundaries(buys: int, sells: int, text: str) -> None:
    ins = build([sol(-1.0)], pools=[pool(1, 1.0, 1.0, age_days=30, buys=buys, sells=sells)])
    card = next(c for c in ins.cards if c.id == "trending_buys_sells")
    assert card.statement.text == text and card.statement.kind == "fact"


def test_buys_sells_card_omitted_without_sells() -> None:
    ins = build([sol(-1.0)], pools=[pool(1, 1.0, 1.0, age_days=30, buys=5, sells=0)])
    assert "trending_buys_sells" not in {c.id for c in ins.cards}
    assert "trending_volume" in {c.id for c in ins.cards}


# -- cards -----------------------------------------------------------------------------------


def test_sol_cards() -> None:
    assert ov.sol_week(-1.99, -3.12) == "SOL is down 3.1% over 7 days."
    # pre = (1 - 0.05) / (1 - 0.08) - 1 = +3.26%
    assert ov.sol_week(-8.0, -5.0) == "SOL was up 3.3% on the week before today's drop."
    assert ov.sol_week(2.0, 1.0) == "SOL was down 1.0% on the week before today's rise."
    assert ov.sol_week(-100.0, -100.0) is None
    assert ov.sol_week(None, 1.0) is None
    assert ov.sol_volume(-2.0, 0.25) == (
        "Volume is 1.2× a usual day: busier than usual as the price fell."
    )
    assert ov.sol_volume(1.99, 1.0) == "Volume is 2.0× a usual day: far busier than usual."
    assert ov.sol_volume(5.0, -0.25) == "Volume is 0.8× a usual day: quieter than usual."
    assert ov.sol_volume(5.0, None) is None


def test_card_takeaways_down_day() -> None:
    rows = down_day()
    rows[0] = sol(-8.4, c7=-5.0, vvm=0.5)
    rows[1] = tr(1, "AAA", -12.0, vvm=0.3)
    ins = build(rows, pools=[pool(1, 10.0, 1.0, age_days=1.0, buys=3, sells=1)], pools_as_of=NOW)
    cards = {c.id: c.statement for c in ins.cards}
    assert list(cards) == [
        "sol_price",
        "sol_volume",
        "change_24h",
        "unusual_volume",
        "biggest_gain",
        "biggest_loss",
        "trending_volume",
        "trending_buys_sells",
        "dex_liquidity",
    ]
    assert cards["unusual_volume"].text == "No tracked token traded at twice its usual volume."
    assert cards["sol_volume"].text == (
        "Volume is 1.5× a usual day: busier than usual as the price fell."
    )
    assert cards["change_24h"].text == (
        f"Without the 1 stable-value token near 0%, the median token moved {M}6.4%."
    )
    assert cards["biggest_gain"].text == "No tracked token gained more than 5% today."
    assert cards["biggest_loss"].text == "2 of 5 tracked tokens lost more than 10% today."
    assert cards["trending_volume"].text == "One of the 1 trending pools opened in the last 7 days."
    assert cards["dex_liquidity"].text == (
        "AAA holds the largest share, 20%, of the DEX liquidity of tracked tokens."
    )
    assert cards["biggest_gain"].kind == "fact" and cards["change_24h"].kind == "analysis"
    inc = {c.id: c.statement for c in build(rows, stablecoins="include").cards}
    assert inc["change_24h"].text.startswith(
        f"Including stable-value tokens, the median token moved {M}"
    )


def test_unusual_card_counts_yield_tokens_only_when_included() -> None:
    rows = [
        sol(-1.0),
        tr(1, "A", -5.0, vvm=1.5, vol=2e6),
        tr(2, "USDY", 0.1, price=1.15, c7=0.3, vvm=3.0, vol=5e6, stable=True, yld=True),
    ]
    ex = {c.id: c.statement.text for c in build(rows).cards}
    assert ex["unusual_volume"] == "A leads at 2.5× its median day."
    inc = {c.id: c.statement.text for c in build(rows, stablecoins="include").cards}
    assert inc["unusual_volume"] == "One of these 2 is a stable-value token."


# -- empty inputs and nulls ------------------------------------------------------------------


def test_empty_rows_no_errors() -> None:
    ins = build([])
    assert ins.headline is None and ins.subline is None and ins.sol_relative is None
    assert ins.glance.model_dump() == {
        "breadth": None,
        "concentration": None,
        "unusual": None,
        "liquidity": None,
    }
    assert ins.unusual is None and ins.money is None and ins.pools is None
    assert ins.cards == []
    assert ins.population.movers == 0


def test_only_sol_and_rows_without_market() -> None:
    ins = build([sol(-2.0), tr(1, "X", None, market=False), tr(2, "Y", None)])
    assert ins.headline is not None and ins.headline.text == "SOL is down 2.0% today."
    assert ins.sol_relative is None and ins.glance.breadth is None
    assert ins.population.tracked_tokens == 2  # X has no market row


def test_missing_sol_and_null_changes() -> None:
    rows = [tr(1, "A", -3.0), tr(2, "B", None), tr(3, "C", 1.0)]
    ins = build(rows)
    assert ins.headline is None and ins.sol_relative is None
    assert ins.glance.breadth is not None
    assert ins.glance.breadth.n == 2
    assert ins.glance.breadth.comparison == f"Median move {M}1.0%."
    blob = json.dumps(ins.model_dump(mode="json"), allow_nan=False)
    assert "NaN" not in blob


def test_nan_inputs_are_ignored() -> None:
    rows = [sol(-1.0), tr(1, "A", float("nan"), vol=float("inf"), liq=float("nan"))]
    ins = build(rows)
    json.dumps(ins.model_dump(mode="json"), allow_nan=False)
    assert ins.population.movers == 0


# -- stablecoin detection --------------------------------------------------------------------


def q(price: float | None, c7: float | None, c24: float | None = 0.0) -> MarketQuote:
    return MarketQuote(coingecko_id="x", price_usd=price, change_7d_pct=c7, change_24h_pct=c24)


def test_price_fallback_rule_boundaries() -> None:
    assert r.stable_kind_by_price(q(0.95, 1.0, 2.0)) == "dollar"
    assert r.stable_kind_by_price(q(1.05, -1.0, -2.0)) == "dollar"
    assert r.stable_kind_by_price(q(1.0501, 0.0)) == "yield"
    assert r.stable_kind_by_price(q(1.5, 0.0)) == "yield"
    assert r.stable_kind_by_price(q(1.51, 0.0)) is None
    assert r.stable_kind_by_price(q(0.949, 0.0)) is None
    assert r.stable_kind_by_price(q(1.0, 1.01)) is None
    assert r.stable_kind_by_price(q(1.0, 0.0, 2.01)) is None
    assert r.stable_kind_by_price(q(1.0, 0.0, None)) == "dollar"  # missing 24h counts as 0
    assert r.stable_kind_by_price(q(1.0, None)) is None
    assert r.stable_kind_by_price(q(None, 0.0)) is None
    assert r.stable_kind_by_price(None) is None


def test_category_flags_override_the_fallback() -> None:
    looks_stable = {"price": 1.0, "c7": 0.0}
    assert r.stable_kind(tr(1, "U", 0.0, **looks_stable)) == "dollar"  # flags unknown: fallback
    # flags say "not a stablecoin", but the behaviour rule still marks a stable-value token
    assert r.stable_kind(tr(1, "U", 0.0, **looks_stable, stable=False, yld=False)) == "value"
    assert r.stable_kind(tr(1, "U", 3.0, price=1.0, stable=False, yld=False)) is None
    assert r.stable_kind(tr(1, "U", 5.0, price=3.0, stable=True)) == "dollar"
    assert r.stable_kind(tr(1, "U", 5.0, price=3.0, stable=True, yld=True)) == "yield"
    assert r.stable_kind(tr(1, "U", 0.0, price=1.2, c7=0.0, stable=None, yld=False)) == "value"
    assert r.stable_kind(tr(1, "U", 0.0, price=1.2, c7=3.0, stable=None, yld=False)) is None


# -- wording ---------------------------------------------------------------------------------


def test_helpers() -> None:
    assert r.sgn(-3.64) == f"{M}3.6%" and r.sgn(2.0) == "+2.0%" and r.sgn(0.0) == "0.0%"
    assert [r.ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22, 23, 101, 111)] == [
        "1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "23rd", "101st",
        "111th",
    ]  # fmt: skip
    assert r.word(9) == "nine" and r.word(10) == "10" and r.cap_word(2) == "Two"
    assert r.dex_name("raydium-clmm") == "Raydium CLMM" and r.dex_name("new-dex") == "New Dex"
    assert r.dex_name(None) is None
    assert r.median([]) is None and r.median([None, 2.0, float("nan")]) == 2.0
    assert r.vol_band(1.0) == "far busier than usual"
    assert r.vol_band(0.25) == "busier than usual"
    assert r.vol_band(-0.25) == "quieter than usual"
    assert r.vol_band(-0.2499) == "about normal"


def test_no_advice_language_in_any_overview_sentence() -> None:
    scenarios = [
        build(down_day(), pools=[pool(1, 10.0, 1.0, age_days=1.0)], pools_as_of=NOW),
        build(down_day(), stablecoins="include"),
        build([sol(4.0), tr(1, "A", 9.0, vvm=2.0, vol=1e6, liq=1e3)]),
        build([sol(0.1), tr(1, "A", 0.0)]),
        build([]),
    ]
    for ins in scenarios:
        assert texts(ins), ins
        assert advice_words(texts(ins)) == []


def test_advice_check_catches_advice_and_allows_trade_counts() -> None:
    bad = [
        "You should buy now.",
        "A good time to sell.",
        "This is a safe token.",
        "Risky pools.",
        "An investment opportunity.",
        "We recommend it.",
        "Investors can buy the dip.",
    ]
    for text in bad:
        assert advice_words([text]), text
    fine = [
        "Buy/sell ratio over 24 hours is 1.10.",
        "Buys outnumbered sells; buys led in 3 of 10 pools.",
        "Buy transactions outnumbered sell transactions over the last 24 hours.",
        "Buy and sell counts were about equal over the last 24 hours.",
        "there were no sells in the last 24 hours",
    ]
    assert advice_words(fine) == []


# -- follow-up wording and rules -------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "art"),
    [
        ("8.4%", "an"), ("11.0%", "an"), ("18%", "an"), ("80%", "an"), ("89.9%", "an"),
        ("800", "an"), ("8,000", "an"), ("11,000", "an"), ("18.5×", "an"), (f"{M}8.4%", "an"),
        ("$8.2M", "an"), ("0.8%", "a"), ("1.2%", "a"), ("100%", "a"), ("9.6%", "a"),
        ("1,800", "a"), ("7.0%", "a"), ("110", "a"), ("", "a"),
    ],
)  # fmt: skip
def test_article_follows_the_spoken_number(text: str, art: str) -> None:
    assert r.article(text) == art
    assert r.with_article(text) == f"{art} {text}"


def test_low_volatility_rule_boundaries() -> None:
    def q(c24: float | None, c7: float | None) -> MarketQuote:
        return MarketQuote(coingecko_id="x", price_usd=105.0, change_24h_pct=c24, change_7d_pct=c7)

    assert r.low_volatility(q(0.5, 1.5)) and r.low_volatility(q(-0.5, -1.5))
    assert not r.low_volatility(q(0.51, 0.0))
    assert not r.low_volatility(q(0.0, 1.51))
    assert not r.low_volatility(q(None, 0.0)) and not r.low_volatility(q(0.0, None))
    assert not r.low_volatility(None)
    # any price: a $105 tokenized fund that barely moves is a stable-value token
    calm = tr(1, "USYC", 0.1, price=105.0, c7=0.3, stable=False, yld=False)
    assert r.stable_kind(calm) == "value"
    flagged = tr(1, "BUIDL", 3.0, price=1.0, c7=4.0, stable=False, yld=False)
    flagged.is_stable_value = True  # a stable-value category beats the behaviour rule
    assert r.stable_kind(flagged) == "value"


def test_stable_value_tokens_leave_movers_and_the_unusual_count() -> None:
    rows = [
        sol(-8.4),
        tr(1, "AAA", -12.0),
        tr(2, "USYC", 0.02, price=112.0, c7=0.2, stable=False, yld=False, vvm=3.0),
        tr(3, "OUSG", -0.1, price=110.0, c7=0.4, stable=False, yld=False),
    ]
    ins = build(rows)
    assert ins.population.stablecoins_excluded == 2
    assert ins.population.label == "1 tracked token besides SOL, 2 stable-value tokens excluded"
    inc = build(rows, stablecoins="include")
    assert inc.unusual is not None and inc.unusual.rows[0].stablecoin == "value"


def surge_rows(n_unusual: int, n_calm: int, *, sol_vvm: float | None = 0.2) -> list[TokenRow]:
    rows = [sol(-5.0, vvm=sol_vvm)]
    rows += [tr(i + 1, f"U{i}", -5.0, vvm=1.0 + i, vol=1e6) for i in range(n_unusual)]
    rows += [tr(100 + i, f"C{i}", -5.0, vvm=0.1) for i in range(n_calm)]
    return rows


def test_surge_at_forty_percent_of_the_base() -> None:
    # SOL is calm (1.2x); 4 of 9 unusual = 40%: market-wide
    u = build(surge_rows(4, 5)).unusual
    assert u is not None and u.market_wide and (u.n, u.base) == (4, 9)
    assert u.reference_multiple == pytest.approx(1.2)
    assert u.answer.text.startswith(
        "Volume surged across the market: 4 of 9 tokens traded at least twice their usual "
        "volume; SOL was at 1.2×. Standing out even so, at least twice SOL's multiple: "
        "U3 (5.0×), U2 (4.0×) and U1 (3.0×)."
    )
    u = build(surge_rows(6, 2)).unusual  # five standouts: three named
    assert u is not None and u.answer.text.endswith("U3 (5.0×), and 2 more.")
    # 4 of 11 is under 40%: not market-wide
    u = build(surge_rows(4, 7)).unusual
    assert u is not None and not u.market_wide
    assert u.answer.text.startswith("4 tokens traded at least twice their usual volume.")


def test_surge_when_sol_itself_is_unusual() -> None:
    ins = build(surge_rows(3, 20, sol_vvm=1.9))  # 3 of 23 besides SOL, which is at 2.9x
    u = ins.unusual
    assert u is not None and u.market_wide
    assert u.answer.text.startswith(
        "Volume surged across the market: 3 of 23 tokens traded at least twice their usual "
        "volume; SOL was at 2.9×."
    )
    assert "No token stood far above the rest." in u.answer.text  # U2 at 4.0x < 2 x 2.9x
    t = ins.glance.unusual
    assert t is not None and t.market_wide
    assert t.state == "Volume surged across the market"
    assert t.comparison == "U2 leads at 4.0×, against SOL at 2.9×."
    assert ins.subline is not None and ins.subline.text == (
        f"Median move {M}5.0%. Volume surged across the market: 3 of 23 tokens traded at least "
        "twice their usual daily volume; SOL was at 2.9×."
    )
    assert all(x.symbol != "SOL" for x in u.rows)  # SOL is in no count


def test_surge_needs_at_least_three_unusual_tokens() -> None:
    u = build(surge_rows(2, 0)).unusual  # 2 of 3, but only two tokens
    assert u is not None and not u.market_wide
    u = build(surge_rows(3, 0)).unusual
    assert u is not None and u.market_wide


def test_thin_only_when_liquidity_is_known() -> None:
    rows = [
        tr(-1, "SOL", -5.0, vol=5e9, liq=10_000.0, vvm=1.5, price=140.0, stable=False),
        tr(1, "NOLIQ", -5.0, vvm=1.5, liq=None),
        tr(2, "THIN", -5.0, vvm=1.5, liq=100_000.0),
        *[tr(10 + i, f"C{i}", -5.0, vvm=0.0) for i in range(10)],
    ]
    u = build(rows).unusual
    assert u is not None
    assert {x.symbol: x.thin_market for x in u.rows} == {"NOLIQ": False, "THIN": True}


def test_whole_percentages_add_up() -> None:
    assert ov.whole_pcts(0.584, 0.82) == (58, 24, 18)
    for lead, top in ((0.3349, 0.9051), (0.125, 0.555), (0.995, 0.999)):
        a, b, c = ov.whole_pcts(lead, top)
        assert a + b + c == 100


def test_alone_only_from_forty_percent() -> None:
    assert ov.lead_phrase("SOL", 0.4, "40%") == "SOL alone took 40%"
    assert ov.lead_phrase("PUMP", 0.3999, "40%") == "PUMP took the largest share, 40%"
    assert (
        ov.lead_phrase("SOL", 0.58, "58%", " of 24h volume") == "SOL alone took 58% of 24h volume"
    )


def test_concentration_names_the_remainder() -> None:
    vols = [58.0, 10.0, 6.0, 5.0, 3.0] + [18.0 / 57] * 57
    rows = [tr(i + 1, f"T{i}", 1.0, vol=v) for i, v in enumerate(vols)]
    s = sol(-1.0)
    s.market.volume_24h_usd = None  # type: ignore[union-attr]
    ins = build([s] + rows)
    c = ins.glance.concentration
    assert c is not None
    assert c.comparison == (
        "T0 alone took 58%; the next four took 24%, and the remaining 57 tokens shared 18%."
    )
    assert ins.money is not None
    assert ins.money.answer.text == (
        "T0 alone took 58% of 24h volume across the 62 tokens with reported volume, and the top "
        "five took 82%."
    )


def test_every_tile_quotes_one_population() -> None:
    """Breadth, headline, cards, concentration, liquidity, unusual volume and the label all quote
    the same N, and SOL is in none of them (live: 55, 56, 57 and 60 side by side)."""
    rows = [
        sol(-2.0, vvm=2.5),  # SOL is unusual itself: still in no count
        tr(1, "A", -3.0, vvm=1.2),
        tr(2, "B", 1.0, vvm=0.2, liq=2_000_000.0),
        tr(3, "NOBASE", 2.0),  # no volume baseline
        tr(4, "NOLIQ", -1.0, vvm=0.1, liq=None),  # no liquidity
        tr(5, "NOCHG", None, vvm=0.1),  # no 24h change: left out, and said so
        tr(6, "NOVOL", 1.0, vol=None),  # no volume: left out
        tr(7, "BIGLOSS", -15.0, vvm=0.1),
    ]
    ins = build(rows)
    n = 5  # A, B, NOBASE, NOLIQ, BIGLOSS
    g = ins.glance
    assert ins.population.movers == ins.population.tokens == n
    assert ins.population.label.startswith(f"{n} tracked tokens besides SOL")
    assert ins.population.label.endswith("; 2 more without a 24h change or volume left out")
    assert g.breadth is not None and g.breadth.n == n
    assert g.unusual is not None and g.unusual.base == n
    assert g.liquidity is not None and g.liquidity.n + g.liquidity.no_data == n
    assert g.liquidity.comparison.split(" of ")[1].split(" ")[0] == str(n)
    assert ins.unusual is not None and ins.unusual.base == n
    assert ins.headline is not None and f" of {n} tracked tokens " in ins.headline.text
    cards = {c.id: c.statement.text for c in ins.cards}
    assert f" of {n} tracked tokens " in cards["biggest_loss"]
    assert ins.sol_relative is not None and ins.sol_relative.n == n
    assert ins.money is not None and f"SOL and {n} other tokens" in ins.money.answer.text
    # SOL (the only unusual-at-2.5x row in the data) is in no unusual row or liquidity row.
    assert all(x.symbol != "SOL" for x in ins.unusual.rows)
    assert all(x.symbol != "SOL" for x in g.liquidity.rows)
    assert advice_words(texts(ins)) == []
