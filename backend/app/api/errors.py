"""Exception handlers. Bodies carry only a stable error code, never upstream text or secrets."""

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.api.limits import RateLimitExceeded
from app.coingecko import (
    ClientUpstreamQuotaExceeded,
    UpstreamBadRequest,
    UpstreamBudgetExceeded,
    UpstreamUnavailable,
)

log = structlog.get_logger(__name__)


class ErrorBody(BaseModel):
    error: str


ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    404: {"model": ErrorBody, "description": "Unknown token or pool"},
    403: {"model": ErrorBody, "description": "Cross-origin request refused"},
    429: {"model": ErrorBody, "description": "Rate limited; see Retry-After"},
    502: {"model": ErrorBody, "description": "Upstream rejected the request"},
    503: {"model": ErrorBody, "description": "Upstream unavailable"},
}


class NotFound(Exception):  # noqa: N818
    """The requested token, pool or report does not exist."""


class CrossOrigin(Exception):  # noqa: N818
    """A mutation whose Origin is missing or is not PUBLIC_BASE_URL."""


class Unauthorized(Exception):  # noqa: N818
    """The route needs a signed-in user and the request has no valid session."""


class WatchlistFullError(Exception):
    """The user's watchlist already holds the maximum number of items."""


class SignInFailed(Exception):  # noqa: N818
    """SIWS sign-in refused; ``code`` is the stable reason (e.g. ``nonce_used``)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _err(status: int, code: str, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": code}, headers=headers)


async def _unavailable(_: Request, exc: Exception) -> JSONResponse:
    return _err(503, "upstream_unavailable")


async def _bad_request(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, UpstreamBadRequest)
    if exc.status == 404:
        return _err(404, "not_found")
    return _err(502, "upstream_error")


async def _not_found(_: Request, exc: Exception) -> JSONResponse:
    return _err(404, "not_found")


async def _cross_origin(_: Request, exc: Exception) -> JSONResponse:
    return _err(403, "cross_origin")


async def _unauthorized(_: Request, exc: Exception) -> JSONResponse:
    return _err(401, "unauthorized")


async def _watchlist_full(_: Request, exc: Exception) -> JSONResponse:
    return _err(409, "watchlist_full")


async def _sign_in_failed(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, SignInFailed)
    return _err(401, exc.code)


async def _rate_limited(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RateLimitExceeded)
    return _err(429, "rate_limited", {"Retry-After": str(exc.retry_after)})


async def _client_quota(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ClientUpstreamQuotaExceeded)
    return _err(429, "rate_limited", {"Retry-After": str(exc.retry_after)})


async def _internal(request: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled_exception", path=request.url.path, error=type(exc).__name__)
    return _err(500, "internal_error")


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(UpstreamUnavailable, _unavailable)
    app.add_exception_handler(UpstreamBudgetExceeded, _unavailable)
    app.add_exception_handler(ClientUpstreamQuotaExceeded, _client_quota)
    app.add_exception_handler(UpstreamBadRequest, _bad_request)
    app.add_exception_handler(NotFound, _not_found)
    app.add_exception_handler(CrossOrigin, _cross_origin)
    app.add_exception_handler(Unauthorized, _unauthorized)
    app.add_exception_handler(SignInFailed, _sign_in_failed)
    app.add_exception_handler(WatchlistFullError, _watchlist_full)
    app.add_exception_handler(RateLimitExceeded, _rate_limited)
    app.add_exception_handler(Exception, _internal)
