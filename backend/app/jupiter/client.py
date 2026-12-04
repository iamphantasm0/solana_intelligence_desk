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
from app.coingecko.ratelimit import UpstreamBudgetExceeded
from app.config import Settings, get_settings
from app.redis import get_redis

log = structlog.get_logger(__name__)

ORDER_PATH = "/swap/v2/order"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
RATE_KEY = "jup:pacer"
MAX_PACE_WAIT_S = 8.0
TIMEOUT_S = 8.0
ATTEMPTS = 2
RETRY_SLEEP_S = 1.0
POLICY = "jupiter_quote"


def _utcnow() -> datetime:
    return datetime.now(UTC)


# KEYS: the pacer key. ARGV: now (ms), gap (ms), max wait (ms).
# Reserve the next free slot; returns the wait in ms, or -1 when the slot is too far away.
_PACE_LUA = """
local now = tonumber(ARGV[1])
local gap = tonumber(ARGV[2])
local nxt = tonumber(redis.call('GET', KEYS[1]) or '0')
local slot = math.max(now, nxt)
if slot - now > tonumber(ARGV[3]) then return -1 end
redis.call('SET', KEYS[1], tostring(slot + gap), 'EX', 120)
return slot - now
"""


class JupiterPacer:
    """Spaces live Jupiter calls at least ``1 / per_second`` seconds apart across all processes
    (the free key allows 1 request a second). ``reserve`` claims the next slot and returns how
    long the caller must wait for it; the caller sleeps, so tests control the sleep."""

    def __init__(
        self,
        redis: Redis,
        per_second: int,
        *,
        key: str = RATE_KEY,
        max_wait_s: float = MAX_PACE_WAIT_S,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._redis = redis
        self._gap_ms = 1000 // max(1, per_second)
        self._key = key
        self._max_wait_ms = int(max_wait_s * 1000)
        self._clock = clock

    async def reserve(self) -> float:
        res: Any = await self._redis.eval(
            _PACE_LUA,
            1,
            self._key,
            str(int(self._clock() * 1000)),
            str(self._gap_ms),
            str(self._max_wait_ms),
        )
        wait_ms = int(res)
        if wait_ms < 0:
            raise UpstreamBudgetExceeded("jupiter pacing queue full")
        return wait_ms / 1000


class JupiterClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        settings: Settings,
        limiter: JupiterPacer,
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
            wait = await self._limiter.reserve()
            if wait > 0:
                await self._sleep(wait)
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
                try:
                    return resp.json()
                except ValueError:  # a 2xx that is not JSON (for example a CDN error page)
                    raise UpstreamUnavailable(POLICY) from None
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
    limiter = JupiterPacer(redis, settings.JUPITER_RATE_LIMIT_PER_SEC)
    return JupiterClient(http, settings, limiter, redis)


async def get_jupiter(request: Request) -> JupiterClient:
    """FastAPI dependency: client over the app-wide httpx.AsyncClient (set in lifespan)."""
    return build_jupiter_client(get_settings(), await get_redis(), request.app.state.http)
