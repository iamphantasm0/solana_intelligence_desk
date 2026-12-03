from typing import Annotated

from fastapi import APIRouter, Depends, Query
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import ERROR_RESPONSES
from app.api.limits import public_cache, read_rate_limit
from app.coingecko import CoinGeckoClient, get_coingecko
from app.db import get_session
from app.domain.schemas import Overview, StablecoinMode
from app.redis import get_redis
from app.services.overview import build_overview

router = APIRouter(
    prefix="/api/v1",
    tags=["overview"],
    dependencies=[Depends(read_rate_limit), Depends(public_cache)],
    responses=ERROR_RESPONSES,
)


@router.get("/overview", response_model=Overview)
async def overview(
    redis: Annotated[Redis, Depends(get_redis)],
    session: Annotated[AsyncSession, Depends(get_session)],
    client: Annotated[CoinGeckoClient, Depends(get_coingecko)],
    stablecoins: Annotated[
        StablecoinMode,
        Query(description="Leave stablecoins out of the insight counts (default) or include them."),
    ] = "exclude",
) -> Overview:
    return await build_overview(redis, session, client, stablecoins=stablecoins)
