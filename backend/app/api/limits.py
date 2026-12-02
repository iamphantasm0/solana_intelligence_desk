"""Canonical API rate limits (defined once, referenced by name) and client IP extraction."""

import ipaddress
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated, Literal

import structlog
from fastapi import Depends, Request, Response
from redis.asyncio import Redis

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
    overwrites X-Forwarded-For with the real peer by default, so its first value is trustworthy."""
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


def rate_limited(rl: RateLimit) -> Callable[..., Awaitable[None]]:
    """Build a FastAPI dependency enforcing ``rl`` with a Redis fixed-window counter."""

    async def dependency(request: Request, redis: Annotated[Redis, Depends(get_redis)]) -> None:
        # TODO(Phase 5): "user_or_ip" keys on the session user id once auth exists.
        subject = client_ip(request, get_settings())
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

    return dependency


async def public_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "public, max-age=30"


read_rate_limit = rate_limited(READ)
