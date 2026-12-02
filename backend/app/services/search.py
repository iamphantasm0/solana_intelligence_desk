"""Search: an address resolves to a token (or pool); text is matched locally with pg_trgm and
topped up from CoinGecko ``/search`` only when the local result is thin.

A string that looks like an address (no spaces, 32+ alphanumerics) but is not valid base58
returns empty results (kind "address") without any upstream call."""

import re
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.coingecko import (
    CoinGeckoClient,
    UpstreamBadRequest,
    UpstreamBudgetExceeded,
    UpstreamUnavailable,
)
from app.domain.schemas import (
    SearchPool,
    SearchResults,
    SearchToken,
    is_solana_address,
    normalise_pool,
)
from app.models import Token
from app.services.registry import resolve_mint

log = structlog.get_logger(__name__)

LOCAL_LIMIT = 10
FALLBACK_BELOW = 5
POOL_LIMIT = 5
_UPSTREAM_ERRORS = (UpstreamUnavailable, UpstreamBudgetExceeded, UpstreamBadRequest)
_ADDRESS_LIKE = re.compile(r"^[A-Za-z0-9]{32,}$")


def _token(t: Token) -> SearchToken:
    return SearchToken(
        mint=t.mint,
        symbol=t.symbol,
        name=t.name,
        image_url=t.image_url,
        market_cap_rank=t.market_cap_rank,
        tracking=t.tracking.value,
    )


def _pool(raw: Any) -> SearchPool | None:
    if not isinstance(raw, dict):
        return None
    row = normalise_pool(raw)
    if not row.address:
        return None
    return SearchPool(address=row.address, name=row.name, dex=row.dex, reserve_usd=row.reserve_usd)


async def _local(session: AsyncSession, q: str) -> list[Token]:
    sim = func.greatest(func.similarity(Token.symbol, q), func.similarity(Token.name, q))
    stmt = (
        select(Token)
        .where(
            Token.symbol.op("%", is_comparison=True)(q)
            | Token.name.op("%", is_comparison=True)(q)
            | Token.symbol.istartswith(q, autoescape=True)
            | Token.name.istartswith(q, autoescape=True)
        )
        .order_by(
            (func.lower(Token.symbol) == q.lower()).desc(),
            sim.desc(),
            Token.market_cap_rank.asc().nulls_last(),
            Token.mint,
        )
        .limit(LOCAL_LIMIT)
    )
    return list((await session.execute(stmt)).scalars().all())


async def _coingecko_tokens(session: AsyncSession, client: CoinGeckoClient, q: str) -> list[Token]:
    try:
        cached = await client.search(q)
    except _UPSTREAM_ERRORS as exc:
        log.warning("search_fallback_failed", part="search", error=type(exc).__name__)
        return []
    ids = [
        c["id"]
        for c in (cached.data or {}).get("coins") or []
        if isinstance(c, dict) and isinstance(c.get("id"), str)
    ]
    if not ids:
        return []
    found = {
        t.coingecko_id: t
        for t in (await session.execute(select(Token).where(Token.coingecko_id.in_(ids))))
        .scalars()
        .all()
    }
    return [found[i] for i in ids if i in found]


async def _pools_for_text(client: CoinGeckoClient, q: str) -> list[SearchPool]:
    try:
        cached = await client.onchain_search_pools(q)
    except _UPSTREAM_ERRORS as exc:
        log.warning("search_fallback_failed", part="pools", error=type(exc).__name__)
        return []
    pools = [_pool(p) for p in (cached.data or {}).get("data") or []]
    return [p for p in pools if p is not None][:POOL_LIMIT]


async def _address(session: AsyncSession, client: CoinGeckoClient, q: str) -> SearchResults:
    token = await resolve_mint(session, client, q)  # local row first, else on-chain lookup
    if token is not None:
        return SearchResults(query=q, kind="address", tokens=[_token(token)], pools=[])
    try:
        cached = await client.onchain_pool(q)
    except UpstreamBadRequest as exc:
        if exc.status == 404:
            return SearchResults(query=q, kind="address", tokens=[], pools=[])
        raise
    data = (cached.data or {}).get("data")
    pool = _pool(data) if isinstance(data, dict) and data.get("attributes") else None
    return SearchResults(query=q, kind="address", tokens=[], pools=[pool] if pool else [])


async def search(session: AsyncSession, client: CoinGeckoClient, q: str) -> SearchResults:
    if is_solana_address(q):
        return await _address(session, client, q)
    if _ADDRESS_LIKE.match(q):
        return SearchResults(query=q, kind="address", tokens=[], pools=[])

    tokens = await _local(session, q)
    if len(tokens) < FALLBACK_BELOW:
        seen = {t.mint for t in tokens}
        for t in await _coingecko_tokens(session, client, q):
            if t.mint not in seen:
                seen.add(t.mint)
                tokens.append(t)
        tokens = tokens[:LOCAL_LIMIT]
    pools = await _pools_for_text(client, q) if not tokens else []
    return SearchResults(query=q, kind="text", tokens=[_token(t) for t in tokens], pools=pools)
