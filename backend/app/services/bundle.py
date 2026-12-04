"""One data bundle per report: the token page's own services (and cache), gathered once and
concurrently. A component that fails becomes None with its reason recorded; the bundle only
fails when the token is unknown (``NotFound``) or the address is invalid (``ValueError``)."""

import asyncio
from collections.abc import Awaitable
from datetime import UTC, datetime
from typing import Literal

import structlog
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import NotFound
from app.coingecko import (
    CoinGeckoClient,
    UpstreamBadRequest,
    UpstreamBudgetExceeded,
    UpstreamUnavailable,
)
from app.domain.schemas import (
    BundleTrade,
    PoolRow,
    TokenBundle,
    TokenDetail,
    TokenMeta,
    TokenWallets,
)
from app.jupiter import JupiterClient
from app.models import Token
from app.models.trade_event import TradeEvent
from app.services.depth import get_token_depth
from app.services.registry import resolve_mint
from app.services.tokens import fetch_token_pools, get_token_chart, get_token_detail
from app.services.wallets import get_token_wallets

log = structlog.get_logger(__name__)

POOLS_IN_REPORT = 10
TRADES_IN_REPORT = 8
CHART_DAYS: Literal[30] = 30
SOURCE_MARKET = "CoinGecko"
SOURCE_ONCHAIN = "GeckoTerminal (CoinGecko API)"
SOURCE_DEPTH = "Jupiter quotes and GeckoTerminal pool data"
_FAILURES = (
    UpstreamUnavailable,
    UpstreamBudgetExceeded,
    UpstreamBadRequest,
)


async def _try[T](coro: Awaitable[T], part: str, unavailable: dict[str, str]) -> T | None:
    try:
        return await coro
    except (*_FAILURES, NotFound) as exc:
        log.warning("bundle_component_failed", part=part, error=type(exc).__name__)
        unavailable[part] = "data_unavailable"
        return None


async def collect_token_bundle(
    redis: Redis,
    session: AsyncSession,
    client: CoinGeckoClient,
    jup: JupiterClient,
    mint: str,
    now: datetime | None = None,
) -> TokenBundle:
    now = now or datetime.now(UTC)
    # Resolved first (sequentially): the session is not safe for concurrent use, and an unknown
    # token must fail the whole bundle. The parts below then find the row in the session.
    token = await resolve_mint(session, client, mint)  # ValueError for a bad address
    if token is None:
        raise NotFound(mint)
    unavailable: dict[str, str] = {}
    detail, chart, pools_res = await asyncio.gather(
        _try(get_token_detail(redis, session, client, mint, now), "token_detail", unavailable),
        _try(get_token_chart(session, client, mint, CHART_DAYS), "price_chart_30d", unavailable),
        _try(fetch_token_pools(session, client, mint), "pools", unavailable),
    )
    # Wallets and depth share the session, so they run one after the other (and after the
    # concurrent parts above). Each fails on its own.
    wallets = await _try(get_token_wallets(session, client, mint), "wallets", unavailable)
    depth = await _try(get_token_depth(session, client, jup, mint), "depth", unavailable)
    trades = await _stored_trades(session, mint, wallets)
    pools: list[PoolRow] = []
    as_of: dict[str, datetime] = {}
    sources: dict[str, str] = {}
    if detail is not None:
        as_of["token_detail"] = detail.as_of or now
        if detail.market is not None:
            sources["market"] = SOURCE_MARKET
        if detail.onchain is not None:
            sources["onchain"] = SOURCE_ONCHAIN
    if chart is not None:
        as_of["price_chart_30d"] = chart.as_of or now
        sources["price_chart_30d"] = (
            SOURCE_MARKET if chart.source == "coingecko_market_chart" else SOURCE_ONCHAIN
        )
    if pools_res is not None:
        pools = pools_res[0][:POOLS_IN_REPORT]
        if pools_res[1] is not None:
            as_of["pools"] = pools_res[1]
            sources["pools"] = SOURCE_ONCHAIN
    if wallets is not None:
        as_of["wallets"] = wallets.as_of
        sources["wallets"] = SOURCE_ONCHAIN
    if depth is not None:
        as_of["depth"] = depth.as_of
        sources["depth"] = SOURCE_DEPTH
    return TokenBundle(
        meta=_meta(token, detail),
        detail=detail,
        chart_30d=chart,
        pools=pools,
        indicators=detail.indicators if detail is not None else {},
        components_as_of=as_of,
        sources=sources,
        unavailable=unavailable,
        wallets=wallets,
        depth=depth,
        trades=trades,
    )


async def _stored_trades(
    session: AsyncSession, mint: str, wallets: TokenWallets | None
) -> list[BundleTrade]:
    """The largest trades inside the window the wallets part describes, read back from the
    trades it just stored (no upstream call). Empty when storage failed or nothing is stored."""
    act = wallets.activity if wallets is not None else None
    if act is None or act.window_start is None or act.window_end is None:
        return []
    try:
        rows = (
            await session.execute(
                select(TradeEvent)
                .where(
                    TradeEvent.mint == mint,
                    TradeEvent.block_time >= act.window_start,
                    TradeEvent.block_time <= act.window_end,
                )
                .order_by(TradeEvent.volume_usd.desc(), TradeEvent.tx_hash)
                .limit(TRADES_IN_REPORT)
            )
        ).scalars()
        return [
            BundleTrade(
                tx_hash=r.tx_hash,
                wallet=r.wallet,
                kind="buy" if r.kind == "buy" else "sell",
                volume_usd=float(r.volume_usd),
                block_time=r.block_time,
                source=r.source,
            )
            for r in rows
        ]
    except SQLAlchemyError as exc:
        log.warning("bundle_trades_failed", error=type(exc).__name__)
        return []


def _meta(token: Token, detail: TokenDetail | None) -> TokenMeta:
    if detail is not None:
        return detail.meta
    return TokenMeta(
        mint=token.mint,
        coingecko_id=token.coingecko_id,
        symbol=token.symbol,
        name=token.name,
        image_url=token.image_url,
    )


def has_usable_data(bundle: TokenBundle) -> bool:
    """False when every component failed (a report would contain nothing but notes)."""
    d = bundle.detail
    return bool(
        (d is not None and (d.market is not None or d.onchain is not None))
        or (bundle.chart_30d is not None and bundle.chart_30d.prices)
        or bundle.pools
    )
