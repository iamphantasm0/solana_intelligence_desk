"""Shared route dependencies."""

import re

from fastapi import Path, Query, Request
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


SEARCH_MIN_LEN = 2
SEARCH_MAX_LEN = 64
_SEARCH_CHARS = re.compile(r"^[A-Za-z0-9 ._\-$]+$")


async def valid_search_query(q: str = Query(max_length=256)) -> str:
    """The stripped query: 2-64 chars from ``[A-Za-z0-9 ._-$]``. Rejected before any work."""
    q = q.strip()
    if not SEARCH_MIN_LEN <= len(q) <= SEARCH_MAX_LEN or not _SEARCH_CHARS.match(q):
        raise RequestValidationError(
            [{"type": "value_error", "loc": ("query", "q"), "msg": "invalid search query"}]
        )
    return q
