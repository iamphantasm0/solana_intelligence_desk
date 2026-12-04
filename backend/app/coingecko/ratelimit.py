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
HOUR_TTL_S = 2 * 3600
INTERACTIVE_TOTAL_FRACTION = 0.98


class UpstreamBudgetExceeded(Exception):  # noqa: N818
    """Raised when the rate limiter or a budget cap refuses an upstream call."""


class ClientUpstreamQuotaExceeded(UpstreamBudgetExceeded):
    """One client IP used up its upstream-miss allowance (see ``api.limits.UPSTREAM_MISS``).
    A subclass of the budget error so every existing degradation path catches it; at the
    route level it maps to 429 with ``Retry-After``."""

    def __init__(self, retry_after: int) -> None:
        super().__init__("client upstream quota exceeded")
        self.retry_after = retry_after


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
        key: str = RATE_KEY,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._redis = redis
        self._limit = limit_per_min
        self._key = key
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
                self._key,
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


# KEYS: all, scheduled, interactive (month), interactive (hour)
# ARGV: priority, scheduled cap, interactive month cap, interactive hour cap, month ttl, hour ttl
# Check and increment in one atomic step. Returns 1 when the call is reserved, else 0.
_RESERVE_LUA = """
local function count(key) return tonumber(redis.call('GET', key) or '0') end
if ARGV[1] == 'scheduled' then
  if count(KEYS[2]) >= tonumber(ARGV[2]) then return 0 end
  redis.call('INCR', KEYS[2])
  redis.call('EXPIRE', KEYS[2], tonumber(ARGV[5]))
else
  if count(KEYS[3]) >= tonumber(ARGV[3]) then return 0 end
  if count(KEYS[4]) >= tonumber(ARGV[4]) then return 0 end
  redis.call('INCR', KEYS[3])
  redis.call('EXPIRE', KEYS[3], tonumber(ARGV[5]))
  redis.call('INCR', KEYS[4])
  redis.call('EXPIRE', KEYS[4], tonumber(ARGV[6]))
end
redis.call('INCR', KEYS[1])
redis.call('EXPIRE', KEYS[1], tonumber(ARGV[5]))
return 1
"""


class BudgetGuard:
    """Monthly and hourly call budget.

    Scheduled calls are refused only at ``scheduled_cap``. Interactive calls are refused once
    the interactive month count reaches ``98% of budget - scheduled_cap`` (so interactive
    traffic can never starve the scheduled allowance) or the hourly interactive cap is hit.
    """

    def __init__(
        self,
        redis: Redis,
        monthly_budget: int,
        scheduled_cap: int,
        interactive_hourly_cap: int = 1500,
        clock: Callable[[], datetime] = _utcnow,
    ) -> None:
        self._redis = redis
        self._budget = monthly_budget
        self._scheduled_cap = scheduled_cap
        self._hourly_cap = interactive_hourly_cap
        self._clock = clock

    @property
    def interactive_monthly_cap(self) -> int:
        return math.floor(INTERACTIVE_TOTAL_FRACTION * self._budget) - self._scheduled_cap

    def _keys(self) -> tuple[str, str, str, str]:
        now = self._clock().astimezone(UTC)
        month = now.strftime("%Y-%m")
        hour = now.strftime("%Y-%m-%dT%H")
        return (
            f"cg:budget:all:{month}",
            f"cg:budget:scheduled:{month}",
            f"cg:budget:interactive:{month}",
            f"cg:budget:interactive:{hour}",
        )

    async def usage(self) -> dict[str, int]:
        all_key, sched_key, inter_key, _ = self._keys()
        a, s, i = await self._redis.mget([all_key, sched_key, inter_key])
        return {"all": int(a or 0), "scheduled": int(s or 0), "interactive": int(i or 0)}

    async def allow(self, priority: Priority) -> bool:
        """Read-only check (job pre-flight). Use ``reserve`` to actually take a slot."""
        all_key, sched_key, inter_key, hour_key = self._keys()
        s, m, h = await self._redis.mget([sched_key, inter_key, hour_key])
        if priority == "scheduled":
            return int(s or 0) < self._scheduled_cap
        return int(m or 0) < self.interactive_monthly_cap and int(h or 0) < self._hourly_cap

    async def reserve(self, priority: Priority) -> bool:
        """Atomically check the caps and count one upstream call. False means refused."""
        res: Any = await self._redis.eval(
            _RESERVE_LUA,
            4,
            *self._keys(),
            priority,
            str(self._scheduled_cap),
            str(self.interactive_monthly_cap),
            str(self._hourly_cap),
            str(BUDGET_TTL_S),
            str(HOUR_TTL_S),
        )
        return int(res) == 1
