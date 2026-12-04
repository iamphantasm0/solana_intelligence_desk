"""Redis-backed read-through cache with a token-owned stampede lock, negative caching of 404s,
per-client upstream-miss accounting and bounded stale fallback."""

import asyncio
import hashlib
import json
import uuid
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
import structlog
from redis.asyncio import Redis

from app.api.limits import (
    UPSTREAM_MISS,
    RateLimitExceeded,
    current_client_ip,
    hit,
    upstream_miss_exempt,
)
from app.coingecko.errors import UpstreamBadRequest, UpstreamUnavailable
from app.coingecko.policies import POLICIES
from app.coingecko.ratelimit import ClientUpstreamQuotaExceeded, Priority, UpstreamBudgetExceeded

log = structlog.get_logger(__name__)

LOCK_TTL_S = 45
LOCK_POLL_TOTAL_S = 5.0
LOCK_POLL_INTERVAL_S = 0.1
NEGATIVE_TTL_S = 600

_RELEASE_LUA = """
if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) end
return 0
"""


@dataclass
class Cached[T]:
    data: T
    as_of: datetime
    stale: bool


@dataclass
class _Entry:
    data: Any
    fetched_at: datetime
    not_found: bool = False


def _utcnow() -> datetime:
    return datetime.now(UTC)


def cache_key(name: str, params: Mapping[str, Any]) -> str:
    canon = json.dumps(params, sort_keys=True, separators=(",", ":"), default=str)
    return f"cg:{name}:{hashlib.sha256(canon.encode()).hexdigest()[:16]}"


async def _read(redis: Redis, key: str) -> _Entry | None:
    raw = await redis.get(key)
    if raw is None:
        return None
    try:
        obj = json.loads(raw)
        fetched_at = datetime.fromisoformat(obj["fetched_at"])
        if obj.get("not_found") is True:
            return _Entry(None, fetched_at, True)
        return _Entry(obj["data"], fetched_at)
    except (ValueError, KeyError, TypeError):
        return None


async def peek(redis: Redis, name: str, params: Mapping[str, Any]) -> Any | None:
    """The cached payload for a request, however old, or None. Never fetches, never charges."""
    entry = await _read(redis, cache_key(name, params))
    return None if entry is None or entry.not_found else entry.data


async def _charge_miss(redis: Redis) -> None:
    """Charge one upstream miss to the current request's client IP (interactive callers).
    Requests for tracked tokens are exempt (see ``api.limits.upstream_miss_exempt``)."""
    ip = current_client_ip.get()
    if ip is None or upstream_miss_exempt.get():
        return
    try:
        await hit(redis, UPSTREAM_MISS, ip)
    except RateLimitExceeded as exc:
        log.warning("client_upstream_quota_exceeded", ip=ip)
        raise ClientUpstreamQuotaExceeded(exc.retry_after) from None


async def cached_fetch[T](
    redis: Redis,
    name: str,
    params: Mapping[str, Any],
    fetcher: Callable[[], Awaitable[T]],
    *,
    clock: Callable[[], datetime] = _utcnow,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    priority: Priority = "scheduled",
    force: bool = False,
) -> Cached[T]:
    """Fresh hit, else fetch under a lock. ``force`` skips the fresh-hit check (scheduled
    refreshes) but still stores. Callers that lose the lock never fetch: they return a stale
    value at once or poll briefly for the holder's result."""
    policy = POLICIES[name]
    key = cache_key(name, params)
    lock_key = "cg:lock:" + key[3:]

    def age(fetched_at: datetime) -> float:
        return (clock() - fetched_at).total_seconds()

    def usable(entry: _Entry | None, limit: float) -> _Entry | None:
        if entry is None or age(entry.fetched_at) > limit:
            return None
        return entry

    def check_negative(entry: _Entry | None) -> None:
        if entry is not None and entry.not_found and age(entry.fetched_at) <= NEGATIVE_TTL_S:
            raise UpstreamBadRequest(name, 404)

    hit_entry = await _read(redis, key)
    if not force:
        check_negative(hit_entry)
        if (fresh := usable(hit_entry, policy.fresh_ttl)) is not None and not fresh.not_found:
            return Cached(fresh.data, fresh.fetched_at, False)
    stale_entry = usable(hit_entry, policy.max_stale)
    stale_data = stale_entry if stale_entry is not None and not stale_entry.not_found else None

    async def fetch_and_store() -> Cached[T]:
        try:
            data = await fetcher()
        except UpstreamBadRequest as exc:
            if exc.status == 404:
                await redis.set(
                    key,
                    json.dumps({"not_found": True, "fetched_at": clock().isoformat()}),
                    ex=NEGATIVE_TTL_S,
                )
            raise
        now = clock()
        await redis.set(
            key,
            json.dumps({"data": data, "fetched_at": now.isoformat()}),
            ex=policy.max_stale,
        )
        return Cached(data, now, False)

    async def release(token: str) -> None:
        await redis.eval(_RELEASE_LUA, 1, lock_key, token)

    async def wait_for_holder() -> Cached[T]:
        waited = 0.0
        while waited < LOCK_POLL_TOTAL_S:
            await sleep(LOCK_POLL_INTERVAL_S)
            waited += LOCK_POLL_INTERVAL_S
            other = await _read(redis, key)
            check_negative(other)
            if (done := usable(other, policy.fresh_ttl)) is not None and not done.not_found:
                return Cached(done.data, done.fetched_at, False)
        raise UpstreamUnavailable(name)

    async def stale_or(exc: Exception) -> Cached[T]:
        latest = usable(await _read(redis, key), policy.max_stale)
        if latest is not None and not latest.not_found:
            return Cached(latest.data, latest.fetched_at, True)
        if isinstance(exc, ClientUpstreamQuotaExceeded):
            raise exc
        raise UpstreamUnavailable(name) from None

    token = uuid.uuid4().hex
    try:
        if await redis.set(lock_key, token, nx=True, ex=LOCK_TTL_S):
            try:
                if priority == "interactive":
                    await _charge_miss(redis)
                return await fetch_and_store()
            finally:
                await release(token)
        if stale_data is not None:
            return Cached(stale_data.data, stale_data.fetched_at, True)
        return await wait_for_holder()
    except (UpstreamUnavailable, UpstreamBudgetExceeded, httpx.HTTPError) as exc:
        return await stale_or(exc)
