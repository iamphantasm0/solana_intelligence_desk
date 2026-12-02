from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import valid_search_query
from app.api.errors import ERROR_RESPONSES
from app.api.limits import public_cache, read_rate_limit
from app.coingecko import CoinGeckoClient, get_coingecko
from app.db import get_session
from app.domain.schemas import SearchResults
from app.services.search import search

router = APIRouter(
    prefix="/api/v1",
    tags=["search"],
    dependencies=[Depends(read_rate_limit), Depends(public_cache)],
    responses=ERROR_RESPONSES,
)


@router.get("/search", response_model=SearchResults)
async def search_route(
    q: Annotated[str, Depends(valid_search_query)],
    session: Annotated[AsyncSession, Depends(get_session)],
    client: Annotated[CoinGeckoClient, Depends(get_coingecko)],
) -> SearchResults:
    return await search(session, client, q)
