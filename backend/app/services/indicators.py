"""Assemble the four indicators from already-fetched parts. Pure: no I/O.

Volume sources are never mixed: a listed token (CoinGecko id) compares CoinGecko aggregate
24h volume with ``coingecko_aggregate`` baselines; an unlisted one compares its pinned top
pool's 24h volume with ``onchain_top_pool`` baselines of that same pool.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.baselines import Baseline
from app.analytics.metrics import (
    SOURCE_AGGREGATE,
    SOURCE_ONCHAIN,
    SOURCE_TOP_POOL,
    buy_sell_ratio,
    dex_volume_to_liquidity,
    not_meaningful,
    top_pool_share,
    volume_vs_median,
)
from app.domain.schemas import (
    BASE_ASSET_MINTS,
    LiquiditySummary,
    MarketQuote,
    Metric,
    OnchainStats,
    PoolRow,
    TokenRow,
    to_top_pool,
)
from app.services.baselines import load_baselines

INDICATOR_KEYS = ("volume_vs_median", "dex_volume_to_liquidity", "top_pool_share", "buy_sell_ratio")
ROW_INDICATOR_KEYS = ("volume_vs_median", "dex_volume_to_liquidity")


@dataclass(frozen=True)
class DetailParts:
    market: MarketQuote | None
    onchain: OnchainStats | None
    top_pool_address: str | None = None  # the pinned (token endpoint's) top pool


class Identified(Protocol):
    """A Token or a TokenRow: a mint and an optional CoinGecko id."""

    @property
    def mint(self) -> str: ...

    @property
    def coingecko_id(self) -> str | None: ...


def _pool_volume(
    pinned: str | None, onchain: OnchainStats | None, pools: Sequence[PoolRow] | None
) -> float | None:
    if pinned is None:
        return None
    if onchain is not None and onchain.top_pool is not None and onchain.top_pool.address == pinned:
        return onchain.top_pool.volume_24h_usd
    for p in pools or []:
        if p.address == pinned:
            return p.volume_24h_usd
    return None


def volume_basis(
    listed: bool,
    market: MarketQuote | None,
    onchain: OnchainStats | None,
    pinned: str | None,
    pools: Sequence[PoolRow] | None = None,
) -> float | None:
    """The 24h volume that ``volume_vs_median`` compares (single source)."""
    if listed:
        return market.volume_24h_usd if market is not None else None
    return _pool_volume(pinned, onchain, pools)


def _volume_metric(
    *,
    listed: bool,
    vol: float | None,
    pinned: str | None,
    baseline: Baseline | None,
    now: datetime,
) -> Metric:
    source = SOURCE_AGGREGATE if listed else SOURCE_TOP_POOL
    if baseline is not None and baseline.source != source:
        baseline = None  # never compare across sources
    if not listed:
        if pinned is None or vol is None:
            return Metric(reason="data_unavailable", source=source)
        if baseline is not None and baseline.days and baseline.pool_address != pinned:
            return Metric(reason="top_pool_changed", source=source)
    days = baseline.days if baseline is not None else []
    return volume_vs_median(
        vol,
        [v for _, v in days],
        source,
        newest_day=days[-1][0] if days else None,
        today=now.date(),
    )


def _dex_metric(onchain: OnchainStats | None) -> Metric:
    if onchain is None:
        return Metric(reason="data_unavailable", source=SOURCE_ONCHAIN)
    return dex_volume_to_liquidity(onchain.volume_24h_usd, onchain.liquidity_usd)


def compute_indicators(
    token: Identified,
    parts: DetailParts,
    pools: Sequence[PoolRow] | None,
    baseline: Baseline | None,
    now: datetime,
) -> dict[str, Metric]:
    """All four indicators. ``pools`` is None when the pools call failed (data_unavailable)."""
    mint = token.mint
    listed = bool(token.coingecko_id)
    vol = volume_basis(listed, parts.market, parts.onchain, parts.top_pool_address, pools)
    out: dict[str, Metric] = {
        "volume_vs_median": _volume_metric(
            listed=listed, vol=vol, pinned=parts.top_pool_address, baseline=baseline, now=now
        )
    }
    if mint in BASE_ASSET_MINTS:
        # SOL's on-chain top pool and reserves are polluted by spam pools.
        for key in INDICATOR_KEYS[1:]:
            out[key] = not_meaningful(SOURCE_ONCHAIN)
        return out
    out["dex_volume_to_liquidity"] = _dex_metric(parts.onchain)
    if pools is None:
        out["top_pool_share"] = Metric(reason="data_unavailable", source=SOURCE_ONCHAIN)
        out["buy_sell_ratio"] = Metric(reason="data_unavailable", source=SOURCE_ONCHAIN)
    elif not pools:
        out["top_pool_share"] = Metric(reason="no_pools", source=SOURCE_ONCHAIN)
        out["buy_sell_ratio"] = Metric(reason="no_pools", source=SOURCE_ONCHAIN)
    else:
        out["top_pool_share"] = top_pool_share([p.reserve_usd for p in pools])
        counted = [p for p in pools if p.buys_24h is not None and p.sells_24h is not None]
        out["buy_sell_ratio"] = (
            buy_sell_ratio(
                sum(p.buys_24h or 0 for p in counted), sum(p.sells_24h or 0 for p in counted)
            )
            if counted
            else Metric(reason="data_unavailable", source=SOURCE_ONCHAIN)
        )
    return out


def liquidity_summary(pools: Sequence[PoolRow] | None) -> LiquiditySummary | None:
    """Total liquidity, top pool and its share, from the SAME pool set as ``top_pool_share``
    and ``buy_sell_ratio`` (the token's pools list), so the numbers on a page always agree.
    None when there is no usable pool."""
    if not pools:
        return None
    priced = [p for p in pools if p.reserve_usd is not None and p.reserve_usd > 0]
    if not priced:
        return None
    share = top_pool_share([p.reserve_usd for p in pools])
    top = max(priced, key=lambda p: p.reserve_usd or 0.0)
    return LiquiditySummary(
        total_usd=sum(p.reserve_usd or 0.0 for p in priced),
        pool_count=len(pools),
        top_pool=to_top_pool(top),
        top_pool_share=share.value,
    )


def row_pinned_pool(row: TokenRow) -> str | None:
    return row.onchain.top_pool.address if row.onchain and row.onchain.top_pool else None


def row_volume(row: TokenRow) -> float | None:
    """The volume that row's ``volume_vs_median`` compares."""
    return volume_basis(bool(row.coingecko_id), row.market, row.onchain, row_pinned_pool(row))


def row_indicators(
    row: TokenRow, baselines: dict[str, Baseline] | None, now: datetime
) -> dict[str, Metric]:
    """``volume_vs_median`` and ``dex_volume_to_liquidity`` for a tracked row."""
    listed = bool(row.coingecko_id)
    source = SOURCE_AGGREGATE if listed else SOURCE_TOP_POOL
    baseline = baselines.get(source) if baselines else None
    out = {
        "volume_vs_median": _volume_metric(
            listed=listed,
            vol=row_volume(row),
            pinned=row_pinned_pool(row),
            baseline=baseline,
            now=now,
        ),
        "dex_volume_to_liquidity": _dex_metric(row.onchain),
    }
    if row.mint in BASE_ASSET_MINTS:
        out["dex_volume_to_liquidity"] = not_meaningful(SOURCE_ONCHAIN)
    return out


async def attach_indicators(session: AsyncSession, rows: Sequence[TokenRow], now: datetime) -> None:
    """Set ``indicators`` on tracked rows: one baselines query for all of them."""
    baselines = await load_baselines(session, [r.mint for r in rows])
    for row in rows:
        row.indicators = row_indicators(row, baselines.get(row.mint), now)
