"""CoinGecko Pro client. Returns raw parsed JSON; normalisation lives elsewhere."""

import asyncio
import random
import time
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from typing import Any, Literal

import httpx
import structlog
from fastapi import Request
from redis.asyncio import Redis

from app.coingecko.cache import Cached, cached_fetch, peek
from app.coingecko.errors import UpstreamBadRequest, UpstreamUnavailable
from app.coingecko.ratelimit import BudgetGuard, Priority, RateLimiter, UpstreamBudgetExceeded
from app.config import Settings, get_settings
from app.redis import get_redis

log = structlog.get_logger(__name__)

MULTI_MAX_ADDRESSES = 50
MARKETS_IDS_MAX = 50
CATEGORY_PAGE_SIZE = 250  # the /coins/markets maximum
MAX_RETRIES = 3
BACKOFF_S = (1.0, 2.0, 4.0)
MAX_429_SLEEP_S = 60.0
INTERACTIVE_ATTEMPTS = 2
INTERACTIVE_MAX_SLEEP_S = 2.0
TIMEOUT_S = 10.0
NETWORK = "/onchain/networks/solana"
_RESET_FORMAT = "%Y-%m-%d %H:%M:%S %z"


def normalise_query(query: str) -> str:
    """Strip, lowercase and collapse spaces so case/spacing variants share one cache entry."""
    return " ".join(query.lower().split())


def _utcnow() -> datetime:
    return datetime.now(UTC)


class CoinGeckoClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        settings: Settings,
        limiter: RateLimiter,
        budget: BudgetGuard,
        redis: Redis,
        *,
        clock: Callable[[], datetime] = _utcnow,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._http = http
        self._base = settings.CG_BASE_URL.rstrip("/")
        self._key = settings.COINGECKO_API_KEY
        self._limiter = limiter
        self._budget = budget
        self._redis = redis
        self._clock = clock
        self._sleep = sleep

    def __repr__(self) -> str:
        return "CoinGeckoClient()"

    # -- transport ---------------------------------------------------------------------------

    def _backoff(self, attempt: int) -> float:
        return BACKOFF_S[min(attempt, len(BACKOFF_S) - 1)] * (1 + random.random() * 0.25)

    def _reset_delay(self, resp: httpx.Response) -> float | None:
        raw = resp.headers.get("x-ratelimit-reset")
        if not raw:
            return None
        try:
            reset = datetime.strptime(raw.strip(), _RESET_FORMAT)
        except ValueError:
            return None
        delay = (reset - self._clock()).total_seconds()
        return min(max(delay, 1.0), MAX_429_SLEEP_S)

    async def _get(
        self, name: str, path: str, params: dict[str, Any] | None, priority: Priority
    ) -> Any:
        url = f"{self._base}{path}"
        headers = {"x-cg-pro-api-key": self._key.get_secret_value(), "accept": "application/json"}
        # Interactive callers are waiting on a response: two attempts, short sleeps.
        last = (INTERACTIVE_ATTEMPTS if priority == "interactive" else MAX_RETRIES + 1) - 1
        for attempt in range(last + 1):
            if not await self._budget.reserve(priority):
                log.warning("cg_budget_refused", endpoint=name, priority=priority)
                raise UpstreamBudgetExceeded(f"budget exhausted for {priority}")
            await self._limiter.acquire()
            started = time.monotonic()
            delay: float | None = None
            try:
                resp = await self._http.get(url, params=params, headers=headers, timeout=TIMEOUT_S)
            except httpx.TransportError:
                log.warning(
                    "cg_request",
                    endpoint=name,
                    status=None,
                    elapsed_ms=round((time.monotonic() - started) * 1000),
                )
                delay = self._backoff(attempt)
            else:
                log.info(
                    "cg_request",
                    endpoint=name,
                    status=resp.status_code,
                    elapsed_ms=round((time.monotonic() - started) * 1000),
                )
                if resp.status_code < 400:
                    return resp.json()
                if resp.status_code == 429:
                    delay = self._reset_delay(resp)
                    if delay is None:
                        delay = self._backoff(attempt)
                elif resp.status_code >= 500:
                    delay = self._backoff(attempt)
                else:
                    raise UpstreamBadRequest(name, resp.status_code)
            if attempt == last:
                break
            if priority == "interactive":
                delay = min(delay, INTERACTIVE_MAX_SLEEP_S)
            await self._sleep(delay)
        raise UpstreamUnavailable(name)

    async def _cached(
        self,
        policy: str,
        path: str,
        params: dict[str, Any] | None,
        priority: Priority,
        force: bool = False,
    ) -> Cached[Any]:
        key_params = {"path": path, **(params or {})}
        return await cached_fetch(
            self._redis,
            policy,
            key_params,
            lambda: self._get(policy, path, params, priority),
            clock=self._clock,
            priority=priority,
            force=force,
        )

    # -- registry / markets ------------------------------------------------------------------

    async def coins_list(
        self, priority: Priority = "interactive", *, force: bool = False
    ) -> Cached[Any]:
        return await self._cached(
            "coins_list", "/coins/list", {"include_platform": "true"}, priority, force
        )

    async def coins_markets_category(
        self,
        category: str = "solana-ecosystem",
        per_page: int = 100,
        priority: Priority = "interactive",
        *,
        force: bool = False,
    ) -> Cached[Any]:
        params = {
            "vs_currency": "usd",
            "category": category,
            "per_page": per_page,
            "price_change_percentage": "24h,7d",
        }
        return await self._cached(
            "coins_markets_category", "/coins/markets", params, priority, force
        )

    async def coins_markets_category_members(
        self,
        category: str,
        page: int = 1,
        per_page: int = CATEGORY_PAGE_SIZE,
        priority: Priority = "interactive",
        *,
        force: bool = False,
    ) -> Cached[Any]:
        """One page of ``/coins/markets?category=`` (market-cap order), used only to read which
        coins belong to a category."""
        params = {"vs_currency": "usd", "category": category, "per_page": per_page, "page": page}
        return await self._cached(
            "coins_markets_category_members", "/coins/markets", params, priority, force
        )

    async def coins_markets_ids(
        self, ids: Sequence[str], priority: Priority = "interactive", *, force: bool = False
    ) -> Cached[Any]:
        if len(ids) > MARKETS_IDS_MAX:
            raise ValueError(f"at most {MARKETS_IDS_MAX} ids per call")
        params = {
            "vs_currency": "usd",
            "ids": ",".join(ids),
            "price_change_percentage": "24h,7d",
        }
        return await self._cached("coins_markets_ids", "/coins/markets", params, priority, force)

    async def onchain_tokens_multi(
        self,
        addresses: Sequence[str],
        *,
        watch: bool = False,
        priority: Priority = "interactive",
        force: bool = False,
    ) -> Cached[Any]:
        if len(addresses) > MULTI_MAX_ADDRESSES:
            raise ValueError(f"at most {MULTI_MAX_ADDRESSES} addresses per call")
        path = f"{NETWORK}/tokens/multi/{','.join(addresses)}"
        name = "onchain_tokens_multi_watch" if watch else "onchain_tokens_multi"
        return await self._cached(name, path, {"include": "top_pools"}, priority, force)

    async def market_chart(
        self,
        coin_id: str,
        days: Literal[1, 7, 30, 90, 365],
        priority: Priority = "interactive",
    ) -> Cached[Any]:
        name = "market_chart_1d" if days == 1 else "market_chart_long"
        params = {"vs_currency": "usd", "days": days}
        return await self._cached(name, f"/coins/{coin_id}/market_chart", params, priority)

    async def market_chart_daily_baseline(
        self, coin_id: str, priority: Priority = "interactive", *, force: bool = False
    ) -> Cached[Any]:
        params = {"vs_currency": "usd", "days": 8, "interval": "daily"}
        return await self._cached(
            "market_chart_daily_baseline",
            f"/coins/{coin_id}/market_chart",
            params,
            priority,
            force,
        )

    async def coin_detail(self, coin_id: str, priority: Priority = "interactive") -> Cached[Any]:
        params = {
            "localization": "false",
            "tickers": "false",
            "community_data": "false",
            "developer_data": "false",
        }
        return await self._cached("coin_detail", f"/coins/{coin_id}", params, priority)

    # -- on-chain ----------------------------------------------------------------------------

    async def trending_pools(self, priority: Priority = "interactive") -> Cached[Any]:
        return await self._cached("trending_pools", f"{NETWORK}/trending_pools", None, priority)

    async def onchain_token(self, mint: str, priority: Priority = "interactive") -> Cached[Any]:
        return await self._cached("onchain_token", f"{NETWORK}/tokens/{mint}", None, priority)

    async def onchain_token_info(
        self, mint: str, priority: Priority = "interactive"
    ) -> Cached[Any]:
        return await self._cached(
            "onchain_token_info", f"{NETWORK}/tokens/{mint}/info", None, priority
        )

    async def onchain_token_pools(
        self, mint: str, priority: Priority = "interactive"
    ) -> Cached[Any]:
        return await self._cached(
            "onchain_token_pools", f"{NETWORK}/tokens/{mint}/pools", None, priority
        )

    async def peek_onchain_token_pools(self, mint: str) -> Any | None:
        """The token's pools if already cached (any age); never calls CoinGecko."""
        return await peek(
            self._redis, "onchain_token_pools", {"path": f"{NETWORK}/tokens/{mint}/pools"}
        )

    async def onchain_pool(self, addr: str, priority: Priority = "interactive") -> Cached[Any]:
        params = {"include": "base_token,quote_token"}
        return await self._cached("onchain_pool", f"{NETWORK}/pools/{addr}", params, priority)

    async def pool_ohlcv_hour(self, addr: str, priority: Priority = "interactive") -> Cached[Any]:
        params = {"aggregate": 1, "limit": 100, "currency": "usd"}
        return await self._cached(
            "pool_ohlcv_hour", f"{NETWORK}/pools/{addr}/ohlcv/hour", params, priority
        )

    async def pool_ohlcv_day(
        self, addr: str, priority: Priority = "interactive", *, force: bool = False
    ) -> Cached[Any]:
        return await self._cached(
            "pool_ohlcv_day",
            f"{NETWORK}/pools/{addr}/ohlcv/day",
            {"currency": "usd"},
            priority,
            force,
        )

    async def onchain_token_trades(
        self, mint: str, priority: Priority = "interactive"
    ) -> Cached[Any]:
        return await self._cached(
            "onchain_token_trades", f"{NETWORK}/tokens/{mint}/trades", None, priority
        )

    # -- wallet intelligence -----------------------------------------------------------------

    async def token_top_traders(
        self,
        mint: str,
        *,
        sort: str = "realized_pnl_usd_desc",
        limit: int = 20,
        priority: Priority = "interactive",
    ) -> Cached[Any]:
        params: dict[str, Any] = {"traders": limit, "include_address_label": "true"}
        if sort != "realized_pnl_usd_desc":  # the API default; only send overrides
            params["sort"] = sort
        return await self._cached(
            "token_top_traders", f"{NETWORK}/tokens/{mint}/top_traders", params, priority
        )

    async def token_top_holders(
        self, mint: str, *, limit: int = 40, priority: Priority = "interactive"
    ) -> Cached[Any]:
        params = {"holders": limit, "include_pnl_details": "true"}
        return await self._cached(
            "token_top_holders", f"{NETWORK}/tokens/{mint}/top_holders", params, priority
        )

    async def wallet_trades(
        self, address: str, *, token: str | None = None, priority: Priority = "interactive"
    ) -> Cached[Any]:
        params = {"token": token} if token else None
        return await self._cached(
            "wallet_trades", f"{NETWORK}/wallets/{address}/trades", params, priority
        )

    async def wallet_pnl(self, address: str, priority: Priority = "interactive") -> Cached[Any]:
        # No network segment in this path; the network is a query parameter.
        return await self._cached(
            "wallet_pnl", f"/onchain/wallets/{address}/pnl", {"networks": "solana"}, priority
        )

    async def onchain_pool_composition(
        self, address: str, priority: Priority = "interactive"
    ) -> Cached[Any]:
        params = {"include": "dex", "include_composition": "true"}
        return await self._cached(
            "onchain_pool_composition", f"{NETWORK}/pools/{address}", params, priority
        )

    # -- search / health ---------------------------------------------------------------------

    async def search(self, query: str, priority: Priority = "interactive") -> Cached[Any]:
        return await self._cached("search", "/search", {"query": normalise_query(query)}, priority)

    async def onchain_search_pools(
        self, query: str, priority: Priority = "interactive"
    ) -> Cached[Any]:
        params = {"query": normalise_query(query), "network": "solana"}
        return await self._cached("onchain_search_pools", "/onchain/search/pools", params, priority)

    async def ping(self, priority: Priority = "interactive") -> bool:
        """Uncached liveness probe; never raises on upstream failure."""
        try:
            await self._get("ping", "/ping", None, priority)
        except (UpstreamUnavailable, UpstreamBudgetExceeded, UpstreamBadRequest):
            return False
        return True


def build_client(settings: Settings, redis: Redis, http: httpx.AsyncClient) -> CoinGeckoClient:
    limiter = RateLimiter(redis, settings.CG_RATE_LIMIT_PER_MIN)
    budget = BudgetGuard(
        redis,
        settings.CG_MONTHLY_BUDGET,
        settings.CG_SCHEDULED_MONTHLY_CAP,
        settings.CG_INTERACTIVE_HOURLY_CAP,
    )
    return CoinGeckoClient(http, settings, limiter, budget, redis)


async def get_coingecko(request: Request) -> CoinGeckoClient:
    """FastAPI dependency: client over the app-wide httpx.AsyncClient (set in lifespan)."""
    return build_client(get_settings(), await get_redis(), request.app.state.http)
