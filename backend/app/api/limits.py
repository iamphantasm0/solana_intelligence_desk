"""Canonical API rate limits (defined once, referenced by name) and client IP extraction."""

import ipaddress
import time
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Annotated, Literal

import structlog
from fastapi import Depends, Request, Response
from redis.asyncio import Redis

from app.auth.sessions import session_user_from_request
from app.config import Settings, get_settings
from app.redis import get_redis

log = structlog.get_logger(__name__)


@dataclass(frozen=True)
class RateLimit:
    name: str
    limit: int
    window_s: int
    key: Literal["ip", "user_or_ip"]


READ = RateLimit("read", 120, 60, "ip")
AUTH = RateLimit("auth", 10, 60, "ip")
REPORT_CREATE = RateLimit("report_create", 5, 3600, "user_or_ip")
# Interactive cache misses that cost an upstream call, per client IP (see coingecko.cache).
UPSTREAM_MISS = RateLimit("upstream_miss", 20, 60, "ip")

# The caller's IP for the current request, set by the READ dependency so the CoinGecko layer
# can charge upstream misses to the right client without threading it through every call.
current_client_ip: ContextVar[str | None] = ContextVar("current_client_ip", default=None)

# True while a token route serves a tracked (core or watch) mint: its upstream misses are not
# charged to the caller's IP. Only the per-IP charge is skipped; the global interactive budget
# (BudgetGuard) still applies. Set it only through ``exempt_upstream_misses``.
upstream_miss_exempt: ContextVar[bool] = ContextVar("upstream_miss_exempt", default=False)


@contextmanager
def exempt_upstream_misses(exempt: bool) -> Iterator[None]:
    """Set ``upstream_miss_exempt`` for the block and always restore the previous value, so the
    flag cannot outlive the request that set it."""
    token = upstream_miss_exempt.set(exempt)
    try:
        yield
    finally:
        upstream_miss_exempt.reset(token)


class RateLimitExceeded(Exception):  # noqa: N818
    def __init__(self, retry_after: int) -> None:
        super().__init__("rate limited")
        self.retry_after = retry_after


def _parse_ip(raw: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(raw.strip())
    except ValueError:
        return None


def _is_trusted(host: str, trusted: list[str]) -> bool:
    addr = _parse_ip(host)
    if addr is None:
        return False
    for entry in trusted:
        try:
            if addr in ipaddress.ip_network(entry.strip(), strict=False):
                return True
        except ValueError:
            continue
    return False


def client_ip(request: Request, settings: Settings) -> str:
    """The caller's IP. The forwarding header is honoured only when the direct peer is a
    trusted proxy, so a client talking to the API directly cannot spoof it. The host Caddy
    sets X-Forwarded-For to the real peer (a single value), so the first value is the one to use.
    This is the only place that interprets forwarding headers (uvicorn's proxy handling is off)."""
    host = request.client.host if request.client else None
    if host is None:
        return "unknown"
    if _is_trusted(host, settings.TRUSTED_PROXY_HOSTS):
        header = request.headers.get(settings.CLIENT_IP_HEADER)
        if header:
            first = header.split(",")[0].strip()
            if _parse_ip(first) is not None:
                return first
    return host


async def hit(redis: Redis, rl: RateLimit, subject: str) -> None:
    """Count one event against ``rl`` for ``subject``; raise ``RateLimitExceeded`` over the
    limit. Fails open when Redis is unavailable."""
    now = int(time.time())
    window_start = now - now % rl.window_s
    key = f"rl:{rl.name}:{subject}:{window_start}"
    try:
        count = int(await redis.incr(key))
        await redis.expire(key, rl.window_s + 1)
    except Exception as exc:  # fail open: rate limiting must not take the API down
        log.warning("rate_limit_redis_error", limit=rl.name, error=type(exc).__name__)
        return
    if count > rl.limit:
        raise RateLimitExceeded(max(1, window_start + rl.window_s - now))


def rate_limited(rl: RateLimit) -> Callable[..., Awaitable[None]]:
    """Build a FastAPI dependency enforcing ``rl`` with a Redis fixed-window counter."""

    async def dependency(request: Request, redis: Annotated[Redis, Depends(get_redis)]) -> None:
        ip = client_ip(request, get_settings())
        current_client_ip.set(ip)  # upstream misses of this request are charged to the caller
        # The IP is always charged, so throwaway sessions on one IP stay bounded by the
        # per-IP rate. A signed-in caller is charged to their user key as well.
        await hit(redis, rl, ip)
        if rl.key == "user_or_ip":
            user = await session_user_from_request(request, redis)
            if user is not None:
                await hit(redis, rl, f"user:{user.user_id}")

    return dependency


async def public_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "public, max-age=30"


async def read_rate_limit(request: Request, redis: Annotated[Redis, Depends(get_redis)]) -> None:
    """The READ limit; also records the caller's IP for upstream-miss accounting."""
    ip = client_ip(request, get_settings())
    current_client_ip.set(ip)
    await hit(redis, READ, ip)
