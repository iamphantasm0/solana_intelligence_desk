from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import valid_wallet_address
from app.api.errors import ERROR_RESPONSES
from app.api.limits import public_cache, read_rate_limit
from app.coingecko import CoinGeckoClient, get_coingecko
from app.db import get_session
from app.domain.schemas import WalletProfile
from app.services.wallets import get_wallet_profile

router = APIRouter(
    prefix="/api/v1/wallets",
    tags=["wallets"],
    dependencies=[Depends(read_rate_limit), Depends(public_cache)],
    responses=ERROR_RESPONSES,
)

WalletAddress = Annotated[str, Depends(valid_wallet_address)]


@router.get("/{address}", response_model=WalletProfile)
async def wallet_profile(
    address: WalletAddress,
    session: Annotated[AsyncSession, Depends(get_session)],
    client: Annotated[CoinGeckoClient, Depends(get_coingecko)],
) -> WalletProfile:
    # Never wrapped in exempt_upstream_misses: arbitrary wallets are the abuse case, so every
    # upstream miss is charged to the caller's IP.
    return await get_wallet_profile(session, client, address)
