from enum import IntEnum
from typing import Annotated, Literal, cast

from fastapi import APIRouter, Depends, Query
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import valid_mint
from app.api.errors import ERROR_RESPONSES
from app.api.limits import exempt_upstream_misses, public_cache, read_rate_limit
from app.coingecko import CoinGeckoClient, get_coingecko
from app.db import get_session
from app.domain.schemas import (
    Page,
    PoolRow,
    Series,
    TokenDepth,
    TokenDetail,
    TokenRow,
    TokenWallets,
)
from app.jupiter import JupiterClient, get_jupiter
from app.redis import get_redis
from app.services.depth import MAX_CUSTOM_USD, MIN_CUSTOM_USD, get_token_depth
from app.services.discovery import MAX_PER_PAGE, Order, SortKey, list_tokens
from app.services.tokens import get_token_chart, get_token_detail, get_token_pools
from app.services.tracked import is_tracked
from app.services.wallets import get_token_wallets

router = APIRouter(
    prefix="/api/v1/tokens",
    tags=["tokens"],
    dependencies=[Depends(read_rate_limit), Depends(public_cache)],
    responses=ERROR_RESPONSES,
)


class ChartDays(IntEnum):
    d1 = 1
    d7 = 7
    d30 = 30
    d90 = 90
    d365 = 365


Session = Annotated[AsyncSession, Depends(get_session)]
Client = Annotated[CoinGeckoClient, Depends(get_coingecko)]
Mint = Annotated[str, Depends(valid_mint)]


@router.get("", response_model=Page[TokenRow])
async def tokens(
    redis: Annotated[Redis, Depends(get_redis)],
    session: Session,
    sort: SortKey = "market_cap",
    order: Order = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    per_page: Annotated[int, Query(ge=1, le=MAX_PER_PAGE)] = 50,
) -> Page[TokenRow]:
    return await list_tokens(redis, session, sort, order, page, per_page)


@router.get("/{mint}", response_model=TokenDetail)
async def token_detail(
    mint: Mint, redis: Annotated[Redis, Depends(get_redis)], session: Session, client: Client
) -> TokenDetail:
    # Tracked tokens are a fixed, small set: their upstream misses are not charged per IP.
    # Unknown mints still are (the abuse case the per-IP cap exists for).
    with exempt_upstream_misses(await is_tracked(session, mint)):
        return await get_token_detail(redis, session, client, mint)


@router.get("/{mint}/chart", response_model=Series)
async def token_chart(
    mint: Mint,
    session: Session,
    client: Client,
    days: ChartDays = ChartDays.d7,
) -> Series:
    with exempt_upstream_misses(await is_tracked(session, mint)):
        return await get_token_chart(
            session, client, mint, cast(Literal[1, 7, 30, 90, 365], int(days))
        )


@router.get("/{mint}/pools", response_model=list[PoolRow])
async def token_pools(mint: Mint, session: Session, client: Client) -> list[PoolRow]:
    with exempt_upstream_misses(await is_tracked(session, mint)):
        return await get_token_pools(session, client, mint)


@router.get("/{mint}/wallets", response_model=TokenWallets)
async def token_wallets(mint: Mint, session: Session, client: Client) -> TokenWallets:
    with exempt_upstream_misses(await is_tracked(session, mint)):
        return await get_token_wallets(session, client, mint)


@router.get("/{mint}/depth", response_model=TokenDepth)
async def token_depth(
    mint: Mint,
    session: Session,
    client: Client,
    jupiter: Annotated[JupiterClient, Depends(get_jupiter)],
    usd: Annotated[int | None, Query(ge=MIN_CUSTOM_USD, le=MAX_CUSTOM_USD)] = None,
) -> TokenDepth:
    """Market depth: estimated price impact of selling standard USD sizes at once (a constant-
    product model of the largest supported pool, and Jupiter's quote). Research only."""
    with exempt_upstream_misses(await is_tracked(session, mint)):
        return await get_token_depth(session, client, jupiter, mint, usd)
