"""Jupiter Swap API V2, used for price quotes only.

The one request this client makes is ``GET /swap/v2/order`` WITHOUT a ``taker``, which answers
with a quote and no transaction (``transaction: null``). It never builds, signs or sends a swap,
and nothing here knows about wallets. The API key travels only in the ``x-api-key`` header and
is never logged. Calls go through the same Redis cache as CoinGecko's (policy ``jupiter_quote``)
but have their own rate limiter key and spend none of the CoinGecko budget.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

import httpx
import structlog
from fastapi import Request
from redis.asyncio import Redis

from app.coingecko.cache import Cached, cached_fetch
from app.coingecko.errors import UpstreamBadRequest, UpstreamUnavailable
from app.coingecko.ratelimit import RateLimiter
from app.config import Settings, get_settings
from app.redis import get_redis

log = structlog.get_logger(__name__)

ORDER_PATH = "/swap/v2/order"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
RATE_KEY = "jup:ratelimit"
TIMEOUT_S = 8.0
ATTEMPTS = 2
RETRY_SLEEP_S = 1.0
POLICY = "jupiter_quote"


def _utcnow() -> datetime:
    return datetime.now(UTC)


class JupiterClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        settings: Settings,
        limiter: RateLimiter,
        redis: Redis,
        *,
        clock: Callable[[], datetime] = _utcnow,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._http = http
        self._base = settings.JUPITER_BASE_URL.rstrip("/")
        self._key = settings.JUPITER_API_KEY
        self._limiter = limiter
        self._redis = redis
        self._clock = clock
        self._sleep = sleep

    def __repr__(self) -> str:
        return "JupiterClient()"

    @property
    def available(self) -> bool:
        """False without an API key: callers report the route as unavailable, never call."""
        return self._key is not None

    async def _get(self, params: dict[str, Any]) -> Any:
        if self._key is None:
            raise UpstreamUnavailable(POLICY)
        headers = {"x-api-key": self._key.get_secret_value(), "accept": "application/json"}
        url = f"{self._base}{ORDER_PATH}"
        for attempt in range(ATTEMPTS):
            await self._limiter.acquire()
            started = time.monotonic()
            status: int | None = None
            try:
                resp = await self._http.get(url, params=params, headers=headers, timeout=TIMEOUT_S)
                status = resp.status_code
            except httpx.TransportError:
                pass
            log.info(
                "jupiter_request",
                endpoint=POLICY,
                status=status,
                elapsed_ms=round((time.monotonic() - started) * 1000),
            )
            if status is not None and status < 400:
                return resp.json()
            if status is not None and status < 500 and status != 429:
                raise UpstreamBadRequest(POLICY, status)
            if attempt + 1 < ATTEMPTS:
                await self._sleep(RETRY_SLEEP_S)
        raise UpstreamUnavailable(POLICY)

    async def quote(self, input_mint: str, output_mint: str, amount_raw: int) -> Cached[Any]:
        """A sell quote of ``amount_raw`` base units of ``input_mint`` for ``output_mint``."""
        params = {
            "inputMint": input_mint,
            "outputMint": output_mint,
            "amount": str(int(amount_raw)),
        }
        return await cached_fetch(
            self._redis,
            POLICY,
            {"path": ORDER_PATH, **params},
            lambda: self._get(params),
            clock=self._clock,
            priority="interactive",
        )


def build_jupiter_client(
    settings: Settings, redis: Redis, http: httpx.AsyncClient
) -> JupiterClient:
    limiter = RateLimiter(redis, settings.JUPITER_RATE_LIMIT_PER_MIN, key=RATE_KEY)
    return JupiterClient(http, settings, limiter, redis)


async def get_jupiter(request: Request) -> JupiterClient:
    """FastAPI dependency: client over the app-wide httpx.AsyncClient (set in lifespan)."""
    return build_jupiter_client(get_settings(), await get_redis(), request.app.state.http)
