"""Market depth for one token: a constant-product model of its largest supported pool next to
Jupiter's quote, for a few standard sell sizes.

This is research on a market ("how deep is it?"), not a trading tool: Jupiter is asked for a
price quote only, there is no wallet input and nothing here prepares a transaction. Every part
degrades alone. A row's Jupiter failure leaves the other rows and the model untouched, and a
status without a number never carries one (``output_usd`` and ``cost_pct`` stay None).
"""

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import NotFound
from app.coingecko import (
    CoinGeckoClient,
    UpstreamBadRequest,
    UpstreamBudgetExceeded,
    UpstreamUnavailable,
)
from app.domain.schemas import (
    AmmDepth,
    DepthPool,
    DepthRow,
    PoolRow,
    RouteDepth,
    TokenDepth,
)
from app.insights.depth import HEADLINE_USD, depth_read
from app.intelligence.depth import cp_sell_output, pool_fee, pool_model
from app.jupiter import USDC_MINT, JupiterClient
from app.services.tokens import fetch_token_pools

log = structlog.get_logger(__name__)

STANDARD_SIZES_USD: tuple[float, ...] = (100.0, 1_000.0, 10_000.0, 50_000.0)
MIN_CUSTOM_USD = 10
MAX_CUSTOM_USD = 1_000_000
USDC_DECIMALS = 6
_NO_ROUTE_STATUSES = (400, 404, 422)  # Jupiter has no route (or refuses this amount)
_UPSTREAM_ERRORS = (UpstreamUnavailable, UpstreamBudgetExceeded, UpstreamBadRequest)

_AMM_NONE = AmmDepth(status="unsupported_pool_model")
_AMM_EMPTY = AmmDepth(status="no_reserves")
_ROUTE_UNAVAILABLE = RouteDepth(status="unavailable")


def _dec(v: Any) -> Decimal | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        d = Decimal(str(v).strip())
    except (InvalidOperation, ValueError):
        return None
    return d if d.is_finite() else None


def _sig3(x: Decimal) -> int:
    """Round to three significant digits so nearby prices share one cached Jupiter quote."""
    if x <= 0:
        return 0
    exp = x.adjusted() - 2
    q = Decimal(1).scaleb(exp) if exp > 0 else Decimal(1)
    return int((x / q).to_integral_value()) * int(q)


class _Reserves:
    """A pool's balances oriented so the token being sold is the input side."""

    def __init__(
        self, reserve_in: Decimal, reserve_out: Decimal, out_price_usd: Decimal, fee: Decimal
    ):
        self.reserve_in = reserve_in
        self.reserve_out = reserve_out
        self.out_price_usd = out_price_usd
        self.fee = fee


def _orient(attrs: dict[str, Any], base_is_token: bool, fee: Decimal) -> _Reserves | None:
    base_bal, quote_bal = (
        _dec(attrs.get("base_token_balance")),
        _dec(attrs.get("quote_token_balance")),
    )
    base_px, quote_px = (
        _dec(attrs.get("base_token_price_usd")),
        _dec(attrs.get("quote_token_price_usd")),
    )
    if base_bal is None or quote_bal is None or base_bal <= 0 or quote_bal <= 0:
        return None
    out_px = quote_px if base_is_token else base_px
    if out_px is None or out_px <= 0:
        return None
    if base_is_token:
        return _Reserves(base_bal, quote_bal, out_px, fee)
    return _Reserves(quote_bal, base_bal, out_px, fee)


def _amm_row(res: _Reserves | None, size_usd: float, price_usd: Decimal | None) -> AmmDepth:
    if res is None or price_usd is None or price_usd <= 0:
        return _AMM_EMPTY
    size = Decimal(str(size_usd))
    amount_in = size / price_usd
    out_tokens = cp_sell_output(res.reserve_in, res.reserve_out, amount_in, res.fee)
    out_usd = out_tokens * res.out_price_usd
    # The cost is the shortfall of what comes out against the size at the token's CoinGecko
    # price, the same basis as output_usd, so output = size x (1 - cost). It includes
    # slippage, the fee and any gap between this pool's price and CoinGecko's.
    return AmmDepth(
        status="ok",
        output_usd=float(out_usd),
        cost_pct=float((1 - out_usd / size) * 100),
    )


def _best_supported_pool(pools: list[PoolRow]) -> PoolRow | None:
    """The largest-reserve pool whose DEX is constant product (pools arrive sorted)."""
    return next(
        (p for p in pools if pool_model(p.dex) == "constant_product" and (p.reserve_usd or 0) > 0),
        None,
    )


def _route_from_quote(
    data: Any, quoted_at: datetime, stale: bool, size_usd: float, in_value_usd: Decimal
) -> RouteDepth:
    """Jupiter's quote on the same basis as the model. The quoted amount is rounded (``_sig3``)
    for caching, so its value at CoinGecko's price (``in_value_usd``) is not exactly the size:
    the cost is the shortfall against that value, and the output is scaled to the size, so
    output = size x (1 - cost). Jupiter's own ``inUsdValue`` is not used."""
    out_raw = _dec(data.get("outAmount")) if isinstance(data, dict) else None
    if out_raw is None or out_raw <= 0 or in_value_usd <= 0:
        return RouteDepth(status="no_route")
    received = 1 - (out_raw / Decimal(10**USDC_DECIMALS)) / in_value_usd  # shortfall fraction
    plan = data.get("routePlan")
    return RouteDepth(
        status="stale" if stale else "ok",
        output_usd=float(Decimal(str(size_usd)) * (1 - received)),
        cost_pct=float(received * 100),
        hops=len(plan) if isinstance(plan, list) else None,
        quoted_at=quoted_at,
    )


async def _quote_row(
    jup: JupiterClient, mint: str, size_usd: float, price_usd: Decimal | None, decimals: int | None
) -> tuple[RouteDepth, datetime | None, bool]:
    if (
        not jup.available
        or mint == USDC_MINT
        or price_usd is None
        or price_usd <= 0
        or decimals is None
    ):
        return _ROUTE_UNAVAILABLE, None, False
    raw = _sig3(Decimal(str(size_usd)) / price_usd * Decimal(10) ** decimals)
    if raw <= 0:
        return _ROUTE_UNAVAILABLE, None, False
    try:
        cached = await jup.quote(mint, USDC_MINT, raw)
    except UpstreamBadRequest as exc:
        log.warning("depth_route_failed", status=exc.status)
        return (
            RouteDepth(status="no_route" if exc.status in _NO_ROUTE_STATUSES else "unavailable"),
            None,
            False,
        )
    except (UpstreamUnavailable, UpstreamBudgetExceeded) as exc:
        log.warning("depth_route_failed", error=type(exc).__name__)
        return _ROUTE_UNAVAILABLE, None, False
    in_value = Decimal(raw) / Decimal(10) ** decimals * price_usd
    route = _route_from_quote(cached.data, cached.as_of, cached.stale, size_usd, in_value)
    return route, cached.as_of, cached.stale


def _difference(amm: AmmDepth, route: RouteDepth) -> float | None:
    """Route cost minus model cost, in percentage points. Both are all-in costs against the
    token's CoinGecko price, so they compare directly."""
    if amm.cost_pct is None or route.cost_pct is None or route.status not in ("ok", "stale"):
        return None
    return route.cost_pct - amm.cost_pct


async def get_token_depth(
    session: AsyncSession,
    client: CoinGeckoClient,
    jup: JupiterClient,
    mint: str,
    usd: int | None = None,
) -> TokenDepth:
    sizes = sorted({*STANDARD_SIZES_USD, *([float(usd)] if usd is not None else [])})
    as_ofs: list[datetime] = []
    stale = False

    # Token price and decimals (also what turns a USD size into raw token units).
    price_usd: Decimal | None = None
    decimals: int | None = None
    try:
        cached = await client.onchain_token(mint)
    except UpstreamBadRequest as exc:
        if exc.status == 404:
            raise NotFound(mint) from None
        log.warning("depth_part_failed", part="token", status=exc.status)
    except (UpstreamUnavailable, UpstreamBudgetExceeded) as exc:
        log.warning("depth_part_failed", part="token", error=type(exc).__name__)
    else:
        attrs = ((cached.data or {}).get("data") or {}).get("attributes") or {}
        price_usd = _dec(attrs.get("price_usd"))
        dec = attrs.get("decimals")
        decimals = (
            dec if isinstance(dec, int) and not isinstance(dec, bool) and 0 <= dec <= 18 else None
        )
        as_ofs.append(cached.as_of)
        stale = stale or cached.stale

    # The constant-product model: the largest supported pool, with its balances.
    reserves: _Reserves | None = None
    depth_pool: DepthPool | None = None
    pools: list[PoolRow] = []
    pools_failed = False
    try:
        pools, pools_as_of = await fetch_token_pools(session, client, mint)
    except NotFound:
        raise
    except _UPSTREAM_ERRORS as exc:
        log.warning("depth_part_failed", part="pools", error=type(exc).__name__)
        pools_failed = True
    else:
        if pools_as_of is not None:
            as_ofs.append(pools_as_of)
    pool = _best_supported_pool(pools)
    if pool is not None:
        try:
            comp = await client.onchain_pool_composition(pool.address)
        except _UPSTREAM_ERRORS as exc:
            log.warning("depth_part_failed", part="composition", error=type(exc).__name__)
        else:
            attrs = ((comp.data or {}).get("data") or {}).get("attributes") or {}
            fee_pct = _dec(attrs.get("pool_fee_percentage"))
            fee_info = pool_fee(pool.dex, fee_pct)
            if fee_info is not None:
                fee, source = fee_info
                depth_pool = DepthPool(
                    address=pool.address,
                    dex=pool.dex,
                    model="constant_product",
                    fee=float(fee),
                    fee_source=source,
                )
                reserves = _orient(attrs, pool.base_mint == mint, fee)
                if price_usd is None:
                    price_usd = (
                        _dec(attrs.get("base_token_price_usd")) if pool.base_mint == mint else None
                    )
            as_ofs.append(comp.as_of)
            stale = stale or comp.stale
    elif pools:
        top = pools[0]
        depth_pool = DepthPool(address=top.address, dex=top.dex, model="unsupported")

    # A failed pools fetch is not "unsupported": without pool data the model has no reserves.
    amm_unsupported = pool is None and not pools_failed
    # One at a time: the Jupiter client paces live calls to the key's rate, and cache hits do
    # not wait. (A burst of parallel quotes would trip the free key's 1 request a second.)
    quotes = [await _quote_row(jup, mint, s, price_usd, decimals) for s in sizes]
    rows: list[DepthRow] = []
    quoted: list[datetime] = []
    for size, (route, q_at, q_stale) in zip(sizes, quotes, strict=True):
        amm = _AMM_NONE if amm_unsupported else _amm_row(reserves, size, price_usd)
        rows.append(
            DepthRow(size_usd=size, amm=amm, route=route, difference_pts=_difference(amm, route))
        )
        if q_at is not None:
            quoted.append(q_at)
            as_ofs.append(q_at)
            stale = stale or q_stale

    headline = float(usd) if usd is not None else HEADLINE_USD
    return TokenDepth(
        sizes_usd=sizes,
        rows=rows,
        pool=depth_pool,
        read=depth_read(rows, depth_pool, headline),
        quoted_at=max(quoted) if quoted else None,
        as_of=min(as_ofs) if as_ofs else datetime.now(UTC),
        stale=stale,
    )
