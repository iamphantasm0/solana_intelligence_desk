"""Per-user watchlists (``watchlist_items``) and the rows the watchlist page shows.

Rows come from the stored ``tracked:*`` parts for core and watch tokens. Watchlisted mints that
are not (or no longer) in a tracked set, because the watch set is capped, are served from the
interactive cache instead: one ``coins/markets?ids=`` batch and one ``tokens/multi`` batch,
each degrading to an empty cell on upstream failure rather than failing the whole list."""

import asyncio
from collections.abc import Awaitable
from datetime import UTC, datetime
from typing import Literal

import structlog
from redis.asyncio import Redis
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.coingecko import (
    MULTI_MAX_ADDRESSES,
    CoinGeckoClient,
    UpstreamBadRequest,
    UpstreamBudgetExceeded,
    UpstreamUnavailable,
)
from app.coingecko.client import MARKETS_IDS_MAX
from app.domain.schemas import (
    MarketQuote,
    OnchainStats,
    TokenRow,
    normalise_market_row,
    normalise_multi,
    suppress_base_asset_onchain,
)
from app.models import Token, TokenTracking, User, WatchlistItem
from app.services.tracked import read_tracked

log = structlog.get_logger(__name__)

MAX_WATCHLIST = 50
_UPSTREAM_ERRORS = (UpstreamUnavailable, UpstreamBudgetExceeded, UpstreamBadRequest)


class WatchlistFull(Exception):  # noqa: N818
    """Adding would exceed ``MAX_WATCHLIST`` items."""


async def list_mints(session: AsyncSession, user_id: int) -> list[str]:
    """The user's mints, newest first."""
    rows = await session.execute(
        select(WatchlistItem.mint)
        .where(WatchlistItem.user_id == user_id)
        .order_by(WatchlistItem.created_at.desc(), WatchlistItem.mint)
    )
    return list(rows.scalars().all())


async def is_watched(session: AsyncSession, user_id: int, mint: str) -> bool:
    return await session.get(WatchlistItem, (user_id, mint)) is not None


async def add_mint(session: AsyncSession, user_id: int, mint: str) -> None:
    """Idempotent add. The user row is locked so concurrent adds cannot exceed the cap."""
    await session.execute(select(User.id).where(User.id == user_id).with_for_update())
    if await is_watched(session, user_id, mint):
        await session.commit()
        return
    count = await session.scalar(
        select(func.count()).select_from(WatchlistItem).where(WatchlistItem.user_id == user_id)
    )
    if (count or 0) >= MAX_WATCHLIST:
        await session.rollback()
        raise WatchlistFull
    await session.execute(
        pg_insert(WatchlistItem)
        .values(user_id=user_id, mint=mint)
        .on_conflict_do_nothing(index_elements=["user_id", "mint"])
    )
    await session.commit()


async def remove_mint(session: AsyncSession, user_id: int, mint: str) -> None:
    await session.execute(
        delete(WatchlistItem).where(WatchlistItem.user_id == user_id, WatchlistItem.mint == mint)
    )
    await session.commit()


async def _attempt[T](coro: Awaitable[T], part: str) -> T | None:
    try:
        return await coro
    except _UPSTREAM_ERRORS as exc:
        log.warning("watchlist_upstream_failed", part=part, error=type(exc).__name__)
        return None


async def _on_demand_rows(client: CoinGeckoClient, tokens: list[Token]) -> list[TokenRow]:
    """Market and on-chain rows for tokens outside the tracked sets (interactive cache)."""
    market: dict[str, tuple[MarketQuote, datetime]] = {}
    onchain: dict[str, tuple[OnchainStats, datetime]] = {}

    async def fetch_market(chunk: list[Token]) -> None:
        by_id = {t.coingecko_id: t for t in chunk if t.coingecko_id}
        if not by_id:
            return
        cached = await client.coins_markets_ids(list(by_id))
        for raw in cached.data or []:
            tok = by_id.get(str(raw.get("id"))) if isinstance(raw, dict) else None
            if tok is not None:
                market[tok.mint] = (normalise_market_row(raw), cached.as_of)

    async def fetch_onchain(chunk: list[Token]) -> None:
        cached = await client.onchain_tokens_multi([t.mint for t in chunk])
        wanted = {t.mint for t in chunk}
        for m, stats in normalise_multi(cached.data or {}).items():
            if m in wanted:
                onchain[m] = (stats, cached.as_of)

    jobs = [
        _attempt(fetch_market(tokens[i : i + MARKETS_IDS_MAX]), "market")
        for i in range(0, len(tokens), MARKETS_IDS_MAX)
    ] + [
        _attempt(fetch_onchain(tokens[i : i + MULTI_MAX_ADDRESSES]), "onchain")
        for i in range(0, len(tokens), MULTI_MAX_ADDRESSES)
    ]
    await asyncio.gather(*jobs)
    rows: list[TokenRow] = []
    for t in tokens:
        m = market.get(t.mint)
        o = onchain.get(t.mint)
        rows.append(
            TokenRow(
                mint=t.mint,
                coingecko_id=t.coingecko_id,
                symbol=t.symbol,
                name=t.name,
                image_url=t.image_url,
                market=m[0] if m else None,
                onchain=suppress_base_asset_onchain(t.mint, o[0]) if o else None,
                market_as_of=m[1] if m else None,
                onchain_as_of=o[1] if o else None,
                is_stablecoin=t.is_stablecoin,
                is_yield_stable=t.is_yield_stable,
                is_stable_value=t.is_stable_value,
            )
        )
    return rows


async def watchlist_rows(
    redis: Redis,
    session: AsyncSession,
    client: CoinGeckoClient,
    user_id: int,
    now: datetime | None = None,
) -> list[TokenRow]:
    """Rows for the user's mints, in watchlist order (newest first). Mints without a token row
    (should not happen: adding resolves the token) are skipped."""
    now = now or datetime.now(UTC)
    mints = await list_mints(session, user_id)
    if not mints:
        return []
    tokens = {
        t.mint: t
        for t in (await session.execute(select(Token).where(Token.mint.in_(mints)))).scalars()
    }
    by_row: dict[str, TokenRow] = {}
    for set_name in ("core", "watch"):
        tracking = TokenTracking(set_name)
        subset = [t for t in tokens.values() if t.tracking == tracking]
        if subset:
            literal: Literal["core", "watch"] = "core" if set_name == "core" else "watch"
            for row in await read_tracked(redis, literal, subset, now):
                by_row[row.mint] = row
    untracked = [t for t in tokens.values() if t.mint not in by_row]
    if untracked:
        for row in await _on_demand_rows(client, untracked):
            by_row[row.mint] = row
    return [by_row[m] for m in mints if m in by_row]
