"""AMM depth model: reference cases computed by hand with exact fractions."""

from decimal import Decimal
from fractions import Fraction

import pytest

from app.domain.schemas import AmmDepth, DepthPool, DepthRow, RouteDepth
from app.insights.depth import depth_read
from app.intelligence.depth import (
    DEFAULT_FEES,
    POOL_MODELS,
    cp_sell_output,
    pool_fee,
    pool_model,
    price_impact,
)
from app.reports.narrative import advice_words

RIN = Decimal(1_000_000)
ROUT = Decimal(500_000)
FEE = Decimal("0.0025")


def exact(amount: int, fee: Fraction) -> Fraction:
    """out = R_out * a(1-f) / (R_in + a(1-f)), by hand."""
    eff = Fraction(amount) * (1 - fee)
    return Fraction(500_000) * eff / (Fraction(1_000_000) + eff)


@pytest.mark.parametrize("amount", [1, 1_000, 100_000, 10_000_000])
def test_cp_sell_output_matches_hand_computation(amount: int) -> None:
    got = cp_sell_output(RIN, ROUT, Decimal(amount), FEE)
    want = exact(amount, Fraction(25, 10_000))
    assert abs(Fraction(got) - want) < Fraction(1, 10**20)


def test_cp_reference_values() -> None:
    # 1,000 in: 997.5 effective -> 500000 * 997.5 / 1000997.5 = 498.2530...
    assert cp_sell_output(RIN, ROUT, Decimal(1000), FEE).quantize(Decimal("0.0001")) == Decimal(
        "498.2530"
    )
    # 100,000 in: 99,750 effective -> 500000 * 99750 / 1099750 = 45,351.216...
    assert cp_sell_output(RIN, ROUT, Decimal(100_000), FEE).quantize(Decimal("0.01")) == Decimal(
        "45351.22"
    )


def test_zero_fee_and_price_impact_closed_form() -> None:
    out = cp_sell_output(RIN, ROUT, Decimal(100_000), Decimal(0))
    assert out.quantize(Decimal("0.01")) == Decimal("45454.55")  # 500000 * 1/11
    # impact = a / (R_in + a) = 100000 / 1100000 = 9.0909...%
    assert price_impact(RIN, ROUT, Decimal(100_000), Decimal(0)).quantize(
        Decimal("0.000001")
    ) == Decimal("0.090909")


def test_price_impact_excludes_the_fee() -> None:
    a = Decimal(1000)
    assert price_impact(RIN, ROUT, a, FEE) == price_impact(RIN, ROUT, a, Decimal(0))
    assert price_impact(RIN, ROUT, Decimal(10_000_000), FEE).quantize(Decimal("0.0001")) == Decimal(
        "0.9091"
    )


def test_amount_larger_than_reserves_stays_below_reserve_out() -> None:
    out = cp_sell_output(RIN, ROUT, Decimal(10**12), FEE)
    assert 0 < out < ROUT
    assert price_impact(RIN, ROUT, Decimal(10**12), FEE) < 1


def test_zero_amount_gives_zero() -> None:
    assert cp_sell_output(RIN, ROUT, Decimal(0), FEE) == 0
    assert price_impact(RIN, ROUT, Decimal(0), FEE) == 0


def test_pool_models_and_fees() -> None:
    assert pool_model("raydium") == pool_model("pumpswap") == "constant_product"
    for dex in (
        "raydium-clmm",
        "orca",
        "meteora",
        "zerofi",
        "pancakeswap-v3-solana",
        "jup-lend-amm",
    ):
        assert POOL_MODELS[dex] == "unsupported"
    assert pool_model("brand-new-dex") == "unsupported"
    assert pool_model(None) == "unsupported"
    assert DEFAULT_FEES == {"raydium": Decimal("0.0025"), "pumpswap": Decimal("0.003")}
    assert pool_fee("raydium", None) == (Decimal("0.0025"), "documented_default")
    assert pool_fee("pumpswap", None) == (Decimal("0.003"), "estimated_third_party")
    assert pool_fee("raydium", Decimal("0.25")) == (Decimal("0.0025"), "pool")
    assert pool_fee("raydium", Decimal("1")) == (Decimal("0.01"), "pool")
    assert pool_fee("orca", None) is None


def _row(size: float, amm: float | None, route: float | None, hops: int = 3) -> DepthRow:
    return DepthRow(
        size_usd=size,
        amm=AmmDepth(status="ok" if amm is not None else "unsupported_pool_model", impact_pct=amm),
        route=RouteDepth(
            status="ok" if route is not None else "no_route", impact_pct=route, hops=hops
        ),
    )


POOL = DepthPool(address="a", dex="raydium", model="constant_product")


def test_depth_read_wording() -> None:
    read = depth_read([_row(10_000, 12.6, 4.1)], POOL)
    assert [s.text for s in read] == [
        "Selling $10K at once would move the price about 12.6% in the largest Raydium pool.",
        "Jupiter's route across 3 pools does better, at 4.1%.",
    ]
    assert read[0].kind == "fact" and read[1].kind == "analysis"


def test_depth_read_variants_and_gaps() -> None:
    assert "does worse" in depth_read([_row(10_000, 2.0, 4.1)], POOL)[1].text
    assert "about the same" in depth_read([_row(10_000, 4.0, 4.1)], POOL)[1].text
    route_only = depth_read([_row(10_000, None, 4.1, hops=1)], None)
    assert len(route_only) == 1 and "across 1 pool " in route_only[0].text
    assert depth_read([_row(10_000, None, None)], None) == []
    assert depth_read([_row(1_000, 1.0, 1.0)], POOL) == []  # headline size absent


def test_depth_read_has_no_advice_words() -> None:
    texts: list[str] = []
    for amm, route in ((12.6, 4.1), (2.0, 4.1), (4.0, 4.1), (None, 4.1), (12.6, None)):
        texts += [s.text for s in depth_read([_row(10_000, amm, route)], POOL)]
    assert len(texts) >= 6
    assert advice_words(texts) == []
