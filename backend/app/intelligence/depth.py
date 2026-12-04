"""Market-depth arithmetic: a constant-product (x*y=k) sell model and the pool/fee tables.

Pure: no I/O. Numbers are Decimal so the hand-computed reference cases in the tests are exact.
This is a model of a market, not of anyone's position: "if this much were sold at once, how far
would the pool's price move".
"""

from decimal import Decimal
from typing import Literal

PoolModel = Literal["constant_product", "unsupported"]
FeeSource = Literal["pool", "documented_default", "estimated_third_party"]

# From docs/capability-matrix.md section 2. Only raydium (AMM v4 / CPMM) and pumpswap are
# x*y=k. Meteora hides DLMM and DAMM under one id, so it cannot be told apart: unsupported.
POOL_MODELS: dict[str, PoolModel] = {
    "raydium": "constant_product",
    "pumpswap": "constant_product",
    "raydium-clmm": "unsupported",
    "orca": "unsupported",
    "meteora": "unsupported",
    "zerofi": "unsupported",
    "pancakeswap-v3-solana": "unsupported",
    "jup-lend-amm": "unsupported",
}

# Fractions (0.0025 = 0.25%). Raydium's is documented; PumpSwap's is third-party reporting.
DEFAULT_FEES: dict[str, Decimal] = {
    "raydium": Decimal("0.0025"),
    "pumpswap": Decimal("0.003"),
}
_DEFAULT_FEE_SOURCE: dict[str, FeeSource] = {
    "raydium": "documented_default",
    "pumpswap": "estimated_third_party",
}

ZERO = Decimal(0)


def pool_model(dex: str | None) -> PoolModel:
    """The model for a DEX id; anything not listed is unsupported."""
    return POOL_MODELS.get(dex or "", "unsupported")


def pool_fee(
    dex: str | None, pool_fee_percentage: Decimal | None
) -> tuple[Decimal, FeeSource] | None:
    """The fee as a fraction and where it came from. ``pool_fee_percentage`` is a percent
    (0.25 means 0.25%) and wins when present. None for a DEX with no known fee."""
    if pool_fee_percentage is not None and pool_fee_percentage >= 0:
        return pool_fee_percentage / 100, "pool"
    if dex in DEFAULT_FEES:
        return DEFAULT_FEES[dex], _DEFAULT_FEE_SOURCE[dex]
    return None


def cp_sell_output(
    reserve_in: Decimal, reserve_out: Decimal, amount_in: Decimal, fee: Decimal
) -> Decimal:
    """Tokens received for selling ``amount_in``: the fee comes off the input first, then
    ``out = reserve_out * eff / (reserve_in + eff)``. Always below ``reserve_out``."""
    if amount_in <= 0 or reserve_in <= 0 or reserve_out <= 0:
        return ZERO
    eff = amount_in * (1 - fee)
    return reserve_out * eff / (reserve_in + eff)


def price_impact(
    reserve_in: Decimal, reserve_out: Decimal, amount_in: Decimal, fee: Decimal
) -> Decimal:
    """The shortfall (a fraction, 0.1 = 10%) of the average execution price against the
    pre-trade spot price ``reserve_out / reserve_in``. The fee is excluded: it is reported
    separately, so ``fee`` only has to be accepted for a symmetrical signature."""
    if amount_in <= 0 or reserve_in <= 0 or reserve_out <= 0:
        return ZERO
    out = cp_sell_output(reserve_in, reserve_out, amount_in, ZERO)
    return 1 - out / (amount_in * (reserve_out / reserve_in))


def all_in_cost(
    reserve_in: Decimal, reserve_out: Decimal, amount_in: Decimal, fee: Decimal
) -> Decimal:
    """The all-in shortfall (a fraction) of what a sale returns against the pre-trade spot
    price ``reserve_out / reserve_in``: curve slippage AND the pool fee. Pure reserve math, so
    no USD price enters it."""
    if amount_in <= 0 or reserve_in <= 0 or reserve_out <= 0:
        return ZERO
    out = cp_sell_output(reserve_in, reserve_out, amount_in, fee)
    return 1 - out / (amount_in * (reserve_out / reserve_in))
