"""Token read and context: exact sentences, boundaries and missing inputs."""

import re

import pytest

from app.domain.schemas import (
    LiquiditySummary,
    MarketQuote,
    Metric,
    OnchainStats,
    PoolRow,
    Statement,
    TokenContext,
    TokenRow,
    TopPool,
)
from app.insights.token import change_line, token_context, token_read, vs_sol, vs_sol_both
from app.reports.narrative import advice_words
from app.services.indicators import liquidity_summary
from tests.support import WSOL, mint

M = "−"
JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"


def quote(
    c24: float | None, c7: float | None, *, mcap: float | None, vol: float | None
) -> MarketQuote:
    return MarketQuote(
        coingecko_id="x",
        price_usd=2.0,
        change_24h_pct=c24,
        change_7d_pct=c7,
        market_cap_usd=mcap,
        volume_24h_usd=vol,
    )


def core_row(
    m: str,
    sym: str,
    c24: float | None,
    *,
    mcap: float | None = None,
    vol: float | None = None,
    dex: float | None = None,
    c7: float | None = 1.0,
    stable: bool | None = False,
) -> TokenRow:
    return TokenRow(
        mint=m,
        coingecko_id=sym.lower(),
        symbol=sym,
        name=sym,
        market=quote(c24, c7, mcap=mcap, vol=vol),
        onchain=OnchainStats(volume_24h_usd=dex) if dex is not None else None,
        is_stablecoin=stable,
        is_yield_stable=False if stable is not None else None,
    )


JUP_MARKET = quote(-9.6, 2.1, mcap=7.5e8, vol=38.1e6)
JUP_ONCHAIN = OnchainStats(volume_24h_usd=3.5e6, liquidity_usd=1e6)


def core() -> list[TokenRow]:
    return [
        core_row(WSOL, "SOL", -8.4, c7=-0.9, mcap=9e10, vol=5e9, dex=1e9),
        core_row(JUP, "JUP", -9.0, mcap=7e8, vol=3e7, dex=3e6),  # the page's values win
        core_row(mint(1), "AAA", -12.0, mcap=1e9, vol=1e7, dex=1e6),
        core_row(mint(2), "BBB", -5.0, mcap=5e8, vol=5e7),
        core_row(mint(3), "CCC", 3.0, mcap=1e8, vol=1e6, dex=4e6),
        core_row(mint(4), "USDC", 0.0, mcap=9e11, vol=9e11, dex=9e11, stable=True),
    ]


def pools() -> list[PoolRow]:
    return [
        PoolRow(
            address=f"pool{i}",
            name=f"JUP / SOL {i}",
            dex="raydium",
            reserve_usd=r,
            volume_24h_usd=1e6 / (i + 1),
        )
        for i, r in enumerate([463.0e3, 300.0e3, 237.0e3])
    ]


def jup_context(
    rows: list[TokenRow] | None = None, ps: list[PoolRow] | None = None
) -> TokenContext:
    ps = pools() if ps is None else ps
    return token_context(
        mint=JUP,
        market=JUP_MARKET,
        onchain=JUP_ONCHAIN,
        liquidity=liquidity_summary(ps),
        core_rows=core() if rows is None else rows,
        sol_mint=WSOL,
    )


def jup_read(ctx: TokenContext, ps: list[PoolRow] | None = None) -> list[Statement]:
    return token_read(
        symbol="JUP",
        market=JUP_MARKET,
        indicators={"volume_vs_median": Metric(value=-0.21)},
        liquidity=liquidity_summary(pools() if ps is None else ps),
        context=ctx,
    )


def test_read_listed_token_exact() -> None:
    ctx = jup_context()
    assert ctx.sol_change_24h_pct == -8.4 and ctx.sol_change_7d_pct == -0.9
    # The top pool's 24h volume over the token's DEX volume across all pools.
    assert ctx.top_pool_volume_share == pytest.approx(1e6 / 3.5e6)
    assert ctx.dex_volume_share == pytest.approx(3.5e6 / 38.1e6)
    read = jup_read(ctx)
    assert [(s.kind, s.text) for s in read] == [
        (
            "fact",
            f"JUP is down 9.6% today and up 2.1% over 7 days: 1.2 points behind SOL today "
            f"({M}8.4%) but 3.0 points ahead of it over the week ({M}0.9%).",
        ),
        (
            "analysis",
            "Trading volume is 0.8× its median day: about normal, even with a 9.6% price move.",
        ),
        (
            "analysis",
            "46% of on-chain liquidity sits in one pool, JUP / SOL 0 on Raydium, but it handled "
            "only 29% of DEX volume, so trading is spread across pools.",
        ),
        (
            "analysis",
            "Only 9.2% of JUP's 24h volume ran through Solana DEX pools; the rest traded on other "
            "markets CoinGecko tracks.",
        ),
    ]
    assert read[0].refs == [
        "change_24h_pct",
        "change_7d_pct",
        "sol_change_24h_pct",
        "sol_change_7d_pct",
    ]
    assert read[2].refs == ["top_pool_share", "top_pool_volume_share"]
    assert advice_words(s.text for s in read) == []


def test_context_ranks_exclude_stablecoins() -> None:
    ctx = jup_context()
    assert ctx.tracked and ctx.population == 5  # SOL, AAA, BBB, CCC and JUP itself
    assert ctx.change_24h is not None
    assert ctx.change_24h.text == "Fell more than 3 of 4 other tracked tokens"
    assert (ctx.change_24h.rank, ctx.change_24h.of) == (4, 5)
    assert ctx.market_cap is not None and ctx.market_cap.text == "3rd largest of 5 tracked tokens"
    assert ctx.volume_24h is not None
    assert ctx.volume_24h.text == "3rd most traded of 5 tracked tokens"
    assert ctx.dex_volume_24h is not None
    # BBB has no DEX data: ranked among the 4 that do, and said so
    assert ctx.dex_volume_24h.text == "3rd by DEX volume of 4 tracked tokens with Solana DEX data"


def strk_pools() -> list[PoolRow]:
    """STRK on 3 Dec: the top pool did $5.01M of the token's $12.64M DEX volume, while the
    listed pools summed only $10.2M (most of the long tail is not in the list)."""
    vols = [5.01e6, 2.6e6, 1.5e6, 1.1e6]
    reserves = [122_925.34, 100e3, 80e3, 68_156.55]
    return [
        PoolRow(address=f"s{i}", name="STRK / USDC", dex="meteora", reserve_usd=r, volume_24h_usd=v)
        for i, (r, v) in enumerate(zip(reserves, vols, strict=True))
    ]


def test_read_and_indicator_card_quote_one_top_pool_volume_share() -> None:
    """The read's "N% of DEX volume" and the Top pool share card use one figure: the top pool's
    24h volume over the token's DEX volume across all pools (the card's own definition), not
    over the pools list's summed volume (which gave 49% against the card's 39.6%)."""
    ps = strk_pools()
    onchain = OnchainStats(volume_24h_usd=12.64e6)
    liquidity = liquidity_summary(ps)
    ctx = token_context(
        mint=mint(7),
        market=None,
        onchain=onchain,
        liquidity=liquidity,
        core_rows=[],
        sol_mint=WSOL,
    )
    assert liquidity.top_pool is not None
    card = min(1.0, (liquidity.top_pool.volume_24h_usd or 0) / 12.64e6)  # IndicatorsPanel
    assert ctx.top_pool_volume_share == pytest.approx(card)
    assert ctx.top_pool_volume_share == pytest.approx(0.396, abs=5e-4)
    read = token_read(symbol="STRK", market=None, indicators={}, liquidity=liquidity, context=ctx)
    assert read[0].text == (
        "33% of on-chain liquidity sits in one pool, STRK / USDC on Meteora, and a similar "
        "40% of DEX volume."
    )


def test_top_pool_volume_share_is_capped_and_needs_dex_volume() -> None:
    ps = strk_pools()

    def share(dex: float | None) -> float | None:
        return token_context(
            mint=mint(7),
            market=None,
            onchain=OnchainStats(volume_24h_usd=dex),
            liquidity=liquidity_summary(ps),
            core_rows=[],
            sol_mint=WSOL,
        ).top_pool_volume_share

    assert share(4e6) == 1.0  # sources disagree: never above 100%
    assert share(0.0) is None and share(None) is None


def test_change_line_directions() -> None:
    others = [-3.0, 0.0, 2.0, 5.0]
    up = change_line(2.5, others)
    assert up is not None and up.text == "Rose more than 3 of 4 other tracked tokens"
    assert (up.rank, up.of) == (2, 5)
    flat = change_line(0.0, others)
    assert flat is not None and flat.text == "Unchanged, while 2 of 4 other tracked tokens rose"
    one = change_line(-1.0, [2.0])
    assert one is not None and one.text == "Fell more than any other tracked token (1 other)"
    assert change_line(None, others) is None
    assert change_line(1.0, []) is None


@pytest.mark.parametrize(
    ("value", "others", "text", "rank"),
    [
        (9.0, [1.0, 2.0, 3.0], "Rose more than any other tracked token (3 others)", 1),
        (9.0, [1.0], "Rose more than any other tracked token (1 other)", 1),
        (-9.0, [-1.0, 2.0, 3.0], "Fell more than any other tracked token (3 others)", 4),
        (0.5, [1.0, 2.0, 3.0], "Rose less than any other tracked token (3 others)", 4),
        (-0.5, [-1.0, -2.0, -3.0], "Fell less than any other tracked token (3 others)", 1),
        # ties keep the counted wording: "any other" would not be true
        (3.0, [1.0, 3.0], "Rose more than 1 of 2 other tracked tokens", 1),
    ],
)
def test_change_line_extremes(value: float, others: list[float], text: str, rank: int) -> None:
    line = change_line(value, others)
    assert line is not None and line.text == text and line.rank == rank


@pytest.mark.parametrize(
    ("value", "first", "last", "middle"),
    [
        ("market_cap_usd", "Largest of 3 tracked tokens", "Smallest of 3 tracked tokens",
         "2nd largest of 3 tracked tokens"),
        ("volume_24h_usd", "Most traded of 3 tracked tokens", "Least traded of 3 tracked tokens",
         "2nd most traded of 3 tracked tokens"),
        ("dex", "Highest DEX volume of 3 tracked tokens", "Lowest DEX volume of 3 tracked tokens",
         "2nd by DEX volume of 3 tracked tokens"),
    ],
)  # fmt: skip
def test_rank_lines_at_first_and_last(value: str, first: str, last: str, middle: str) -> None:
    rows = [
        core_row(WSOL, "SOL", -1.0, mcap=100.0, vol=100.0, dex=100.0),
        core_row(mint(1), "AAA", -1.0, mcap=50.0, vol=50.0, dex=50.0),
        core_row(JUP, "JUP", -1.0),
    ]

    def line(x: float) -> str | None:
        ctx = token_context(
            mint=JUP,
            market=quote(-1.0, None, mcap=x, vol=x),
            onchain=OnchainStats(volume_24h_usd=x),
            liquidity=None,
            core_rows=rows,
            sol_mint=WSOL,
        )
        got = {
            "market_cap_usd": ctx.market_cap,
            "volume_24h_usd": ctx.volume_24h,
            "dex": ctx.dex_volume_24h,
        }[value]
        return got.text if got is not None else None

    assert line(200.0) == first
    assert line(10.0) == last
    assert line(75.0) == middle


def test_untracked_token_has_null_context_lines() -> None:
    rows = [r for r in core() if r.mint != JUP]
    ctx = jup_context(rows)
    assert not ctx.tracked and ctx.population is None
    assert ctx.change_24h is None and ctx.market_cap is None
    assert ctx.volume_24h is None and ctx.dex_volume_24h is None
    assert ctx.sol_change_24h_pct == -8.4  # the read still compares with SOL


def test_no_snapshot_drops_the_sol_comparison() -> None:
    ctx = jup_context([])
    read = jup_read(ctx)
    assert read[0].text == "JUP is down 9.6% today and up 2.1% over 7 days."
    assert read[0].refs == ["change_24h_pct", "change_7d_pct"]


@pytest.mark.parametrize(
    ("token", "sol", "text"),
    [
        (-7.4, -8.4, f"1.0 points ahead of SOL ({M}8.4%)"),
        (-7.41, -8.4, f"in line with SOL ({M}8.4%)"),
        (-9.4, -8.4, f"1.0 points behind SOL ({M}8.4%)"),
        (3.0, 3.0, "in line with SOL (+3.0%)"),
    ],
)
def test_vs_sol_boundary(token: float, sol: float, text: str) -> None:
    assert vs_sol(token, sol) == text


def test_sol_page_has_no_comparison_liquidity_or_dex_share() -> None:
    sol_market = quote(-8.4, -0.9, mcap=9e10, vol=5e9)
    ctx = token_context(
        mint=WSOL,
        market=sol_market,
        onchain=OnchainStats(volume_24h_usd=1e9),
        liquidity=None,
        core_rows=core(),
        sol_mint=WSOL,
        base_asset=True,
    )
    assert ctx.sol_change_24h_pct is None and ctx.dex_volume_share is None
    assert ctx.dex_volume_24h is None and ctx.market_cap is not None
    read = token_read(
        symbol="SOL",
        market=sol_market,
        indicators={"volume_vs_median": Metric(value=0.4)},
        liquidity=None,
        context=ctx,
    )
    assert [s.text for s in read] == [
        "SOL is down 8.4% today and down 0.9% over 7 days.",
        "Trading volume is 1.4× its median day: busier than usual.",
    ]


def test_onchain_only_token_and_zero_pools() -> None:
    onchain = OnchainStats(volume_24h_usd=2e6, liquidity_usd=9e5)
    ctx = token_context(
        mint=mint(9),
        market=None,
        onchain=onchain,
        liquidity=liquidity_summary(pools()),
        core_rows=core(),
        sol_mint=WSOL,
    )
    read = token_read(
        symbol="WARREN",
        market=None,
        indicators={"volume_vs_median": Metric(reason="baseline_too_low")},
        liquidity=liquidity_summary(pools()),
        context=ctx,
    )
    assert [s.refs[0] for s in read] == ["top_pool_share"]  # pool sentence only
    empty = token_context(
        mint=mint(9),
        market=None,
        onchain=None,
        liquidity=None,
        core_rows=[],
        sol_mint=WSOL,
    )
    assert empty.top_pool_volume_share is None and empty.dex_volume_share is None
    assert token_read(symbol="X", market=None, indicators={}, liquidity=None, context=empty) == []


def test_null_market_values() -> None:
    market = quote(None, None, mcap=None, vol=None)
    ctx = token_context(
        mint=JUP,
        market=market,
        onchain=None,
        liquidity=None,
        core_rows=core(),
        sol_mint=WSOL,
    )
    assert ctx.tracked and ctx.change_24h is None and ctx.market_cap is None
    read = token_read(
        symbol="JUP",
        market=market,
        indicators={"volume_vs_median": Metric(value=None)},
        liquidity=None,
        context=ctx,
    )
    assert read == []


def summary(share: float, pool_count: int = 3) -> LiquiditySummary:
    return LiquiditySummary(
        total_usd=1.0,
        pool_count=pool_count,
        top_pool=TopPool(address="p", name="JUP / USDC", dex="meteora-dlmm"),
        top_pool_share=share,
    )


@pytest.mark.parametrize(
    ("share", "vol_share", "clause"),
    [
        (0.5, 0.6, "and a similar 60% of DEX volume"),
        (0.5, 0.4, "and a similar 40% of DEX volume"),
        (0.5, 0.61, "and it handled 61% of DEX volume, so most trading runs through it"),
        (
            0.5,
            0.39,
            "but it handled only 39% of DEX volume, so trading is spread across pools",
        ),
    ],
)
def test_pool_sentence_gap_boundaries(share: float, vol_share: float, clause: str) -> None:
    ctx = TokenContext(top_pool_volume_share=vol_share)
    read = token_read(
        symbol="JUP", market=None, indicators={}, liquidity=summary(share), context=ctx
    )
    assert read[0].text == (
        f"{round(share * 100)}% of on-chain liquidity sits in one pool, JUP / USDC on Meteora "
        f"DLMM, {clause}."
    )


def test_single_pool_sentence() -> None:
    ctx = TokenContext(top_pool_volume_share=1.0)
    read = token_read(
        symbol="X", market=None, indicators={}, liquidity=summary(1.0, pool_count=1), context=ctx
    )
    assert read[0].text == (
        "All on-chain liquidity and DEX volume sit in one pool, JUP / USDC on Meteora DLMM."
    )


@pytest.mark.parametrize(
    ("share", "text"),
    [
        (0.2499, "Only 25% of X's 24h volume ran through Solana DEX pools; the rest traded on "
         "other markets CoinGecko tracks."),
        (0.25, "About 25% of X's 24h volume ran through Solana DEX pools."),
        (0.5999, "About 60% of X's 24h volume ran through Solana DEX pools."),
        (0.6, "Most of X's 24h volume, 60%, ran through Solana DEX pools."),
        (1.0, "Most of X's 24h volume, 100%, ran through Solana DEX pools."),
        (1.2, "Solana DEX volume for X was larger than CoinGecko's all-market volume, so the two "
         "sources do not line up for this token."),
    ],
)  # fmt: skip
def test_dex_share_boundaries(share: float, text: str) -> None:
    ctx = TokenContext(dex_volume_share=share)
    read = token_read(symbol="X", market=None, indicators={}, liquidity=None, context=ctx)
    assert [s.text for s in read] == [text]


def test_volume_band_tail_boundaries() -> None:
    def text(c24: float, v: float) -> str:
        read = token_read(
            symbol="X",
            market=quote(c24, None, mcap=None, vol=None),
            indicators={"volume_vs_median": Metric(value=v)},
            liquidity=None,
            context=TokenContext(),
        )
        return read[1].text

    assert text(5.0, 0.2) == (
        "Trading volume is 1.2× its median day: about normal, even with a 5.0% price move."
    )
    assert text(4.99, 0.2) == "Trading volume is 1.2× its median day: about normal."
    assert text(-6.0, 0.25) == "Trading volume is 1.2× its median day: busier than usual."


@pytest.mark.parametrize(
    ("c24", "s24", "c7", "s7", "text"),
    [
        (-8.4, -8.6, -8.0, -8.1,
         f"in line with SOL both today ({M}8.6%) and over the week ({M}8.1%)"),
        (-9.6, -8.4, -3.9, -0.9,
         f"1.2 points behind SOL today ({M}8.4%) and 3.0 points behind over the week ({M}0.9%)"),
        (2.0, -1.0, 4.0, 1.0,
         f"3.0 points ahead of SOL today ({M}1.0%) and 3.0 points ahead over the week (+1.0%)"),
        (-10.5, -8.4, -1.0, -0.9,
         f"2.1 points behind SOL today ({M}8.4%) but in line with it over the week ({M}0.9%)"),
        (-8.4, -8.4, 2.1, -0.9,
         f"in line with SOL today ({M}8.4%) but 3.0 points ahead of it over the week ({M}0.9%)"),
    ],
)  # fmt: skip
def test_vs_sol_both_merges_or_contrasts(
    c24: float, s24: float, c7: float, s7: float, text: str
) -> None:
    assert vs_sol_both(c24, s24, c7, s7) == text


def test_read_merges_a_shared_relation_into_one_clause() -> None:
    market = quote(-8.4, -8.0, mcap=None, vol=None)
    ctx = TokenContext(sol_change_24h_pct=-8.6, sol_change_7d_pct=-8.1)
    read = token_read(symbol="X", market=market, indicators={}, liquidity=None, context=ctx)
    assert read[0].text == (
        f"X is down 8.4% today and down 8.0% over 7 days: in line with SOL both today ({M}8.6%) "
        f"and over the week ({M}8.1%)."
    )
    # no 7-day figure: today only
    market = quote(-8.4, None, mcap=None, vol=None)
    read = token_read(symbol="X", market=market, indicators={}, liquidity=None, context=ctx)
    assert read[0].text == f"X is down 8.4% today: in line with SOL today ({M}8.6%)."


def test_volume_tail_uses_an_before_eight_and_eleven() -> None:
    def text(c24: float) -> str:
        read = token_read(
            symbol="X",
            market=quote(c24, None, mcap=None, vol=None),
            indicators={"volume_vs_median": Metric(value=0.0)},
            liquidity=None,
            context=TokenContext(),
        )
        return read[1].text

    assert text(-8.4).endswith("even with an 8.4% price move.")
    assert text(11.0).endswith("even with an 11.0% price move.")
    assert text(18.2).endswith("even with an 18.2% price move.")
    assert text(-9.6).endswith("even with a 9.6% price move.")


def test_calm_sol_stays_in_the_context_population() -> None:
    rows = core()
    rows[0] = core_row(WSOL, "SOL", 0.2, c7=0.5, mcap=9e10, vol=5e9, dex=1e9)  # low volatility
    ctx = jup_context(rows)
    assert ctx.population == 5  # SOL is never a stable-value token


def one_population_rows() -> list[TokenRow]:
    return [
        core_row(WSOL, "SOL", -8.4, mcap=9e10, vol=5e9, dex=1e9),
        core_row(JUP, "JUP", -9.0, mcap=7e8, vol=3e7, dex=3e6),
        core_row(mint(1), "AAA", -12.0, mcap=1e9, vol=1e7, dex=1e6),
        core_row(mint(2), "BBB", -5.0, mcap=5e8, vol=5e7, dex=2e6),
        core_row(mint(3), "CCC", 3.0, mcap=1e8, vol=1e6),  # no Solana DEX data
        core_row(mint(4), "DDD", None, mcap=2e8, vol=2e6, dex=5e6),  # no 24h change
        core_row(mint(5), "USDC", 0.0, mcap=9e11, vol=9e11, dex=9e11, stable=True),
    ]


def test_every_token_page_rank_quotes_one_population() -> None:
    """Price, market cap, volume and DEX volume rank against one population: the non-stablecoin
    tracked tokens (SOL included). A total is that N, N-1 "other" tokens, or a named subset of
    tokens that have the metric (live: 57, 60, 60 and 58 side by side)."""
    ctx = jup_context(one_population_rows())
    n = 6  # SOL, JUP itself, AAA, BBB, CCC, DDD
    assert ctx.tracked and ctx.population == n
    lines = {
        "change": ctx.change_24h,
        "cap": ctx.market_cap,
        "vol": ctx.volume_24h,
        "dex": ctx.dex_volume_24h,
    }
    assert all(line is not None for line in lines.values())
    texts = {k: line.text for k, line in lines.items() if line is not None}
    # Everyone has a market cap and volume: the plain population, the token itself counted.
    assert texts["cap"] == "3rd largest of 6 tracked tokens"
    assert texts["vol"] == "3rd most traded of 6 tracked tokens"
    # DDD has no 24h change: the "other" count is named as a subset of the 5 others.
    assert texts["change"] == "Fell more than 3 of 4 other tracked tokens with a 24h change"
    # CCC has no DEX data: ranked among the 5 that do, and said so.
    assert texts["dex"] == "3rd by DEX volume of 5 tracked tokens with Solana DEX data"
    for key, line in lines.items():
        assert line is not None
        total = int(re.search(r"of (\d+)", line.text).group(1))  # type: ignore[union-attr]
        if " with " in line.text:
            assert total <= n, key  # an explicitly labelled subset
        elif "other" in line.text:
            assert total == n - 1, key
        else:
            assert total == n and line.of == n, key
    assert advice_words(texts.values()) == []


def test_complete_data_quotes_the_same_n_everywhere() -> None:
    rows = [r for r in one_population_rows() if r.symbol not in {"CCC", "DDD"}]
    rows.append(core_row(mint(6), "EEE", 1.0, mcap=3e8, vol=3e6, dex=7e6))
    ctx = jup_context(rows)
    assert ctx.population == 5
    assert ctx.change_24h is not None and ctx.change_24h.text.endswith("of 4 other tracked tokens")
    for line in (ctx.market_cap, ctx.volume_24h, ctx.dex_volume_24h):
        assert line is not None and line.text.endswith("of 5 tracked tokens") and line.of == 5


def test_stablecoin_page_is_outside_the_population() -> None:
    """A stablecoin is not in the non-stablecoin population: no rank lines, no crash."""
    usdc = mint(5)
    ctx = token_context(
        mint=usdc,
        market=quote(0.0, 0.0, mcap=9e11, vol=9e11),
        onchain=OnchainStats(volume_24h_usd=9e11),
        liquidity=None,
        core_rows=one_population_rows(),
        sol_mint=WSOL,
    )
    assert ctx.tracked and ctx.population == 6
    assert ctx.change_24h is None and ctx.market_cap is None
    assert ctx.volume_24h is None and ctx.dex_volume_24h is None
