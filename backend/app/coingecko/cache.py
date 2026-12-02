"""Redis-backed read-through cache with stampede lock and bounded stale fallback."""

import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from redis.asyncio import Redis

from app.coingecko.errors import UpstreamUnavailable
from app.coingecko.policies import POLICIES
from app.coingecko.ratelimit import UpstreamBudgetExceeded

LOCK_TTL_S = 15
LOCK_POLL_TOTAL_S = 5.0
LOCK_POLL_INTERVAL_S = 0.1


@dataclass
class Cached[T]:
    data: T
    as_of: datetime
    stale: bool


def _utcnow() -> datetime:
    return datetime.now(UTC)


def cache_key(name: str, params: Mapping[str, Any]) -> str:
    canon = json.dumps(params, sort_keys=True, separators=(",", ":"), default=str)
    return f"cg:{name}:{hashlib.sha256(canon.encode()).hexdigest()[:16]}"


async def _read(redis: Redis, key: str) -> tuple[Any, datetime] | None:
    raw = await redis.get(key)
    if raw is None:
        return None
    try:
        obj = json.loads(raw)
        return obj["data"], datetime.fromisoformat(obj["fetched_at"])
    except (ValueError, KeyError, TypeError):
        return None


async def cached_fetch[T](
    redis: Redis,
    name: str,
    params: Mapping[str, Any],
    fetcher: Callable[[], Awaitable[T]],
    *,
    clock: Callable[[], datetime] = _utcnow,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> Cached[T]:
    policy = POLICIES[name]
    key = cache_key(name, params)
    lock_key = "cg:lock:" + key[3:]

    def age(fetched_at: datetime) -> float:
        return (clock() - fetched_at).total_seconds()

    hit = await _read(redis, key)
    if hit is not None and age(hit[1]) <= policy.fresh_ttl:
        return Cached(hit[0], hit[1], False)

    async def fetch_and_store() -> Cached[T]:
        data = await fetcher()
        now = clock()
        await redis.set(
            key,
            json.dumps({"data": data, "fetched_at": now.isoformat()}),
            ex=policy.max_stale,
        )
        return Cached(data, now, False)

    try:
        if await redis.set(lock_key, "1", nx=True, ex=LOCK_TTL_S):
            try:
                return await fetch_and_store()
            finally:
                await redis.delete(lock_key)
        waited = 0.0
        while waited < LOCK_POLL_TOTAL_S:
            await sleep(LOCK_POLL_INTERVAL_S)
            waited += LOCK_POLL_INTERVAL_S
            other = await _read(redis, key)
            if other is not None and age(other[1]) <= policy.fresh_ttl:
                return Cached(other[0], other[1], False)
        return await fetch_and_store()
    except (UpstreamUnavailable, UpstreamBudgetExceeded, httpx.HTTPError):
        latest = await _read(redis, key)
        if latest is not None and age(latest[1]) <= policy.max_stale:
            return Cached(latest[0], latest[1], True)
        raise UpstreamUnavailable(name) from None
