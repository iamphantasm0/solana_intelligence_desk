from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import valid_pool_address
from app.api.errors import ERROR_RESPONSES
from app.api.limits import public_cache, read_rate_limit
from app.coingecko import CoinGeckoClient, get_coingecko
from app.domain.schemas import PoolDetail, Series
from app.services.pools import get_pool, get_pool_ohlcv

router = APIRouter(
    prefix="/api/v1/pools",
    tags=["pools"],
    dependencies=[Depends(read_rate_limit), Depends(public_cache)],
    responses=ERROR_RESPONSES,
)

Client = Annotated[CoinGeckoClient, Depends(get_coingecko)]
Address = Annotated[str, Depends(valid_pool_address)]


@router.get("/{address}", response_model=PoolDetail)
async def pool_detail(address: Address, client: Client) -> PoolDetail:
    return await get_pool(client, address)


@router.get("/{address}/ohlcv", response_model=Series)
async def pool_ohlcv(address: Address, client: Client) -> Series:
    return await get_pool_ohlcv(client, address)
