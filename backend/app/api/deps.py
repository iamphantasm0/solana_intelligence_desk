"""Shared route dependencies."""

import re
from urllib.parse import urlsplit

from fastapi import Path, Query, Request
from fastapi.exceptions import RequestValidationError

from app.api.errors import CrossOrigin
from app.config import get_settings
from app.domain.schemas import is_solana_address

_DEFAULT_PORTS = {"http": 80, "https": 443}


def _origin_tuple(url: str) -> tuple[str, str, int] | None:
    """(scheme, host, port) of an origin or URL; None when it is not a plain http(s) origin."""
    try:
        parts = urlsplit(url.strip())
        scheme, host = parts.scheme.lower(), (parts.hostname or "").lower()
        if scheme not in _DEFAULT_PORTS or not host:
            return None
        return scheme, host, parts.port or _DEFAULT_PORTS[scheme]
    except ValueError:
        return None


async def require_same_origin(request: Request) -> None:
    """Mutations need an ``Origin`` header equal to ``PUBLIC_BASE_URL`` (scheme, host, port).
    A missing, ``null`` or different Origin is refused with 403 ``cross_origin``."""
    origin = request.headers.get("origin")
    expected = _origin_tuple(get_settings().PUBLIC_BASE_URL)
    if not origin or expected is None or _origin_tuple(origin) != expected:
        raise CrossOrigin()


def _invalid(name: str) -> RequestValidationError:
    return RequestValidationError(
        [{"type": "value_error", "loc": ("path", name), "msg": "invalid Solana address"}]
    )


async def valid_mint(request: Request, mint: str = Path(max_length=128)) -> str:
    if not is_solana_address(mint):
        raise _invalid("mint")
    return mint


async def valid_address(request: Request, address: str = Path(max_length=128)) -> str:
    if not is_solana_address(address):
        raise _invalid("address")
    return address


# Pool and wallet routes both take a base58 ``{address}``.
valid_pool_address = valid_address
valid_wallet_address = valid_address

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
