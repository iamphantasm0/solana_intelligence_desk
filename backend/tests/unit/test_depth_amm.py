"""AMM depth model: reference cases computed by hand with exact fractions."""

from decimal import Decimal
from fractions import Fraction

import pytest

from app.domain.schemas import AmmDepth, DepthPool, DepthRow, RouteDepth
from app.insights.depth import depth_read
from app.intelligence.depth import (
    DEFAULT_FEES,
    POOL_MODELS,
    all_in_cost,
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


def test_all_in_cost_hand_computed() -> None:
    # Fee 0: cost = slippage = a / (R_in + a); 100,000 / 1,100,000 = 0.090909...
    assert all_in_cost(RIN, ROUT, Decimal(100_000), Decimal(0)).quantize(
        Decimal("0.000001")
    ) == Decimal("0.090909")
    # Fee 0.25%: out = 45351.2162 (hand: 500000*99750/1099750); spot value = 100000 * 0.5 =
    # 50000; cost = 1 - 45351.2162/50000 = 0.0929757...
    assert all_in_cost(RIN, ROUT, Decimal(100_000), FEE).quantize(Decimal("0.000001")) == Decimal(
        "0.092976"
    )
    # Tiny sale: cost is about the fee itself (0.25%) plus negligible slippage.
    assert all_in_cost(RIN, ROUT, Decimal(1), FEE).quantize(Decimal("0.0001")) == Decimal("0.0025")
    # With a fee the all-in cost exceeds the fee-free slippage by about the fee.
    a = Decimal(1000)
    assert all_in_cost(RIN, ROUT, a, FEE) > price_impact(RIN, ROUT, a, FEE)
    assert all_in_cost(RIN, ROUT, Decimal(0), FEE) == 0


def _row(size: float, amm: float | None, route: float | None, hops: int = 3) -> DepthRow:
    return DepthRow(
        size_usd=size,
        amm=AmmDepth(status="ok" if amm is not None else "unsupported_pool_model", cost_pct=amm),
        route=RouteDepth(
            status="ok" if route is not None else "no_route", cost_pct=route, hops=hops
        ),
    )


POOL = DepthPool(
    address="a",
    dex="raydium",
    model="constant_product",
    fee=0.0025,
    fee_source="documented_default",
)


def test_depth_read_both_available() -> None:
    read = depth_read([_row(10_000, 12.6, 4.1)], POOL)
    assert [s.text for s in read] == [
        "Selling $10K at once through the Raydium pool alone would cost about 12.6%, "
        "including its 0.25% fee.",
        "Jupiter's quote, which can route across venues, implies about 4.1%.",
    ]
    assert read[0].kind == "fact" and read[1].kind == "analysis"
    # No verdict wording, whichever side is lower.
    for amm, route in ((2.0, 4.1), (4.0, 4.1), (12.6, 4.1)):
        text = " ".join(s.text for s in depth_read([_row(10_000, amm, route)], POOL))
        assert not any(w in text for w in ("better", "worse", "same"))


def test_depth_read_only_one_side_and_gaps() -> None:
    only_amm = depth_read([_row(10_000, 12.6, None)], POOL)
    assert len(only_amm) == 1 and only_amm[0].text.startswith("Selling $10K at once through the")
    only_route = depth_read([_row(10_000, None, 4.1, hops=3)], None)
    assert [s.text for s in only_route] == [
        "Jupiter's quote for selling $10K implies a cost of about 4.1% across 3 pools."
    ]
    assert only_route[0].kind == "fact"
    assert depth_read([_row(10_000, None, None)], None) == []
    assert depth_read([_row(1_000, 1.0, 1.0)], POOL) == []  # headline size absent


def test_difference_pts_is_cost_versus_cost_in_points() -> None:
    from app.services.depth import _difference

    amm = AmmDepth(status="ok", output_usd=1.0, cost_pct=12.6)
    ok = RouteDepth(status="ok", cost_pct=4.1, hops=1)
    assert _difference(amm, ok) == pytest.approx(-8.5)
    assert _difference(amm, ok.model_copy(update={"status": "stale"})) == pytest.approx(-8.5)
    assert _difference(amm, RouteDepth(status="no_route")) is None
    assert _difference(amm, RouteDepth(status="unavailable")) is None
    assert _difference(AmmDepth(status="unsupported_pool_model"), ok) is None
    assert _difference(AmmDepth(status="no_reserves"), ok) is None


def test_depth_read_has_no_advice_words() -> None:
    texts: list[str] = []
    for amm, route in ((12.6, 4.1), (2.0, 4.1), (4.0, 4.1), (None, 4.1), (12.6, None)):
        texts += [s.text for s in depth_read([_row(10_000, amm, route)], POOL)]
    assert len(texts) >= 6
    assert advice_words(texts) == []
