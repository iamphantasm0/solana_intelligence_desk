"""Global (cross-process) rate limiter and monthly budget guards backed by Redis."""

import asyncio
import math
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any, Literal

from redis.asyncio import Redis

Priority = Literal["interactive", "scheduled"]

RATE_KEY = "cg:ratelimit"
BUDGET_TTL_S = 40 * 24 * 3600
SCHEDULED_TOTAL_FRACTION = 0.8
INTERACTIVE_TOTAL_FRACTION = 0.98


class UpstreamBudgetExceeded(Exception):  # noqa: N818
    """Raised when the rate limiter or monthly budget refuses an upstream call."""


# KEYS[1]=zset, ARGV: now (s), window (s), limit, member
# Returns 0 when the slot was taken, otherwise milliseconds until the oldest entry expires.
_ACQUIRE_LUA = """
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
if redis.call('ZCARD', KEYS[1]) < limit then
  redis.call('ZADD', KEYS[1], now, ARGV[4])
  redis.call('PEXPIRE', KEYS[1], math.ceil(window * 1000) + 1000)
  return 0
end
local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
local wait_s = tonumber(oldest[2]) + window - now
return math.max(1, math.ceil(wait_s * 1000))
"""


class RateLimiter:
    def __init__(
        self,
        redis: Redis,
        limit_per_min: int,
        window_s: int = 60,
        max_wait_s: float = 10.0,
        *,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._redis = redis
        self._limit = limit_per_min
        self._window = window_s
        self._max_wait = max_wait_s
        self._clock = clock
        self._sleep = sleep

    async def acquire(self) -> None:
        waited = 0.0
        while True:
            now = self._clock()
            res: Any = await self._redis.eval(
                _ACQUIRE_LUA,
                1,
                RATE_KEY,
                repr(now),
                str(self._window),
                str(self._limit),
                f"{now}:{uuid.uuid4().hex}",
            )
            wait_ms = int(res)
            if wait_ms == 0:
                return
            wait = wait_ms / 1000
            if waited + wait > self._max_wait:
                raise UpstreamBudgetExceeded("rate limit window full")
            await self._sleep(wait)
            waited += wait


def _utcnow() -> datetime:
    return datetime.now(UTC)


class BudgetGuard:
    def __init__(
        self,
        redis: Redis,
        monthly_budget: int,
        scheduled_cap: int,
        clock: Callable[[], datetime] = _utcnow,
    ) -> None:
        self._redis = redis
        self._budget = monthly_budget
        self._scheduled_cap = scheduled_cap
        self._clock = clock

    def _keys(self) -> tuple[str, str]:
        month = self._clock().astimezone(UTC).strftime("%Y-%m")
        return f"cg:budget:all:{month}", f"cg:budget:scheduled:{month}"

    async def usage(self) -> dict[str, int]:
        all_key, sched_key = self._keys()
        a, s = await self._redis.mget([all_key, sched_key])
        return {"all": int(a or 0), "scheduled": int(s or 0)}

    async def allow(self, priority: Priority) -> bool:
        u = await self.usage()
        if priority == "scheduled":
            return u["scheduled"] < self._scheduled_cap and u["all"] < math.floor(
                SCHEDULED_TOTAL_FRACTION * self._budget
            )
        return u["all"] < math.floor(INTERACTIVE_TOTAL_FRACTION * self._budget)

    async def record(self, priority: Priority) -> None:
        all_key, sched_key = self._keys()
        pipe = self._redis.pipeline()
        pipe.incr(all_key)
        pipe.expire(all_key, BUDGET_TTL_S)
        if priority == "scheduled":
            pipe.incr(sched_key)
            pipe.expire(sched_key, BUDGET_TTL_S)
        await pipe.execute()
