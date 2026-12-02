"""Shared route dependencies."""

from fastapi import Path, Request
from fastapi.exceptions import RequestValidationError

from app.domain.schemas import is_solana_address


def _invalid(name: str) -> RequestValidationError:
    return RequestValidationError(
        [{"type": "value_error", "loc": ("path", name), "msg": "invalid Solana address"}]
    )


async def valid_mint(request: Request, mint: str = Path(max_length=128)) -> str:
    if not is_solana_address(mint):
        raise _invalid("mint")
    return mint


async def valid_pool_address(request: Request, address: str = Path(max_length=128)) -> str:
    if not is_solana_address(address):
        raise _invalid("address")
    return address
