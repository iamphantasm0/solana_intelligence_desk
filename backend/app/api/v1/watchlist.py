"""The signed-in user's watchlist. Every route needs a session; mutations also need a
same-origin request. Responses are per-user, so never cacheable."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_same_origin, valid_mint
from app.api.errors import ERROR_RESPONSES, ErrorBody, NotFound, WatchlistFullError
from app.api.limits import read_rate_limit
from app.auth.deps import CurrentUser
from app.coingecko import CoinGeckoClient, get_coingecko
from app.db import get_session
from app.domain.schemas import TokenRow
from app.redis import get_redis
from app.services.alerts import AlertView, recent_alerts
from app.services.registry import resolve_mint
from app.services.watchlist import (
    MAX_WATCHLIST,
    WatchlistFull,
    add_mint,
    is_watched,
    list_mints,
    remove_mint,
    watchlist_rows,
)

RESPONSES: dict[int | str, dict[str, object]] = {
    **ERROR_RESPONSES,
    401: {"model": ErrorBody, "description": "No valid session"},
    409: {"model": ErrorBody, "description": "Watchlist is full"},
}

router = APIRouter(
    prefix="/api/v1/watchlist",
    tags=["watchlist"],
    dependencies=[Depends(read_rate_limit)],
    responses=RESPONSES,
)

Session = Annotated[AsyncSession, Depends(get_session)]
Mint = Annotated[str, Depends(valid_mint)]


class WatchlistRows(BaseModel):
    items: list[TokenRow]
    max: int = MAX_WATCHLIST


class WatchlistMints(BaseModel):
    mints: list[str]
    max: int = MAX_WATCHLIST


@router.get("", response_model=WatchlistRows)
async def get_watchlist(
    user: CurrentUser,
    response: Response,
    redis: Annotated[Redis, Depends(get_redis)],
    session: Session,
    client: Annotated[CoinGeckoClient, Depends(get_coingecko)],
) -> WatchlistRows:
    response.headers["Cache-Control"] = "no-store"
    return WatchlistRows(items=await watchlist_rows(redis, session, client, user.user_id))


class WatchlistAlerts(BaseModel):
    items: list[AlertView]
    window_days: int = 7


@router.get("/alerts", response_model=WatchlistAlerts)
async def get_watchlist_alerts(
    user: CurrentUser, response: Response, session: Session
) -> WatchlistAlerts:
    """Volume and liquidity changes on the user's mints in the last 7 days, newest first. Built
    from stored observations only: no upstream calls."""
    response.headers["Cache-Control"] = "no-store"
    return WatchlistAlerts(
        items=await recent_alerts(session, await list_mints(session, user.user_id))
    )


@router.get("/mints", response_model=WatchlistMints)
async def get_watchlist_mints(
    user: CurrentUser, response: Response, session: Session
) -> WatchlistMints:
    """Only the mint addresses (no upstream data): drives the star state on token pages."""
    response.headers["Cache-Control"] = "no-store"
    return WatchlistMints(mints=await list_mints(session, user.user_id))


@router.put(
    "/{mint}",
    status_code=204,
    response_class=Response,
    dependencies=[Depends(require_same_origin)],
)
async def add_to_watchlist(
    mint: Mint,
    user: CurrentUser,
    session: Session,
    client: Annotated[CoinGeckoClient, Depends(get_coingecko)],
) -> Response:
    """Idempotent. Unknown tokens are resolved (and registered) first; 404 when none exists."""
    if not await is_watched(session, user.user_id, mint):
        if await resolve_mint(session, client, mint) is None:
            raise NotFound(mint)
        try:
            await add_mint(session, user.user_id, mint)
        except WatchlistFull:
            raise WatchlistFullError from None
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.delete(
    "/{mint}",
    status_code=204,
    response_class=Response,
    dependencies=[Depends(require_same_origin)],
)
async def remove_from_watchlist(mint: Mint, user: CurrentUser, session: Session) -> Response:
    """Idempotent: removing a mint that is not on the list is fine."""
    await remove_mint(session, user.user_id, mint)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
