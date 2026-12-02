import asyncio
from datetime import UTC, datetime

import fakeredis
import pytest

from app.coingecko.ratelimit import BudgetGuard, RateLimiter, UpstreamBudgetExceeded


class FakeTime:
    def __init__(self, t: float = 1000.0) -> None:
        self.t = t
        self.sleeps: list[float] = []

    def now(self) -> float:
        return self.t

    async def sleep(self, s: float) -> None:
        self.sleeps.append(s)
        self.t += s


@pytest.fixture
def redis() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis()


async def test_allows_up_to_limit_then_waits(redis: fakeredis.FakeAsyncRedis) -> None:
    ft = FakeTime()
    rl = RateLimiter(redis, 3, window_s=60, max_wait_s=70, clock=ft.now, sleep=ft.sleep)
    for _ in range(3):
        await rl.acquire()
        ft.t += 1
    assert ft.sleeps == []
    await rl.acquire()  # oldest at t=1000, now 1003 -> wait 57s
    assert len(ft.sleeps) == 1
    assert ft.sleeps[0] == pytest.approx(57.0, abs=0.01)


async def test_raises_when_wait_exceeds_max(redis: fakeredis.FakeAsyncRedis) -> None:
    ft = FakeTime()
    rl = RateLimiter(redis, 1, window_s=60, max_wait_s=10, clock=ft.now, sleep=ft.sleep)
    await rl.acquire()
    with pytest.raises(UpstreamBudgetExceeded):
        await rl.acquire()
    assert ft.sleeps == []


def _guard(
    redis: fakeredis.FakeAsyncRedis, now: list[datetime], hourly: int = 10**6
) -> BudgetGuard:
    return BudgetGuard(redis, 1000, 100, hourly, clock=lambda: now[0])


async def _bump(g: BudgetGuard, priority: str, n: int) -> None:
    for _ in range(n):
        assert await g.reserve(priority)  # type: ignore[arg-type]


NOW = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)


async def test_scheduled_blocked_only_at_scheduled_cap(redis: fakeredis.FakeAsyncRedis) -> None:
    g = _guard(redis, [NOW])
    await _bump(g, "scheduled", 99)
    assert await g.allow("scheduled")
    assert await g.reserve("scheduled")
    assert not await g.allow("scheduled")
    assert not await g.reserve("scheduled")
    assert await g.allow("interactive")
    assert await g.usage() == {"all": 100, "scheduled": 100, "interactive": 0}


async def test_scheduled_not_limited_by_total_usage(redis: fakeredis.FakeAsyncRedis) -> None:
    g = _guard(redis, [NOW])
    await _bump(g, "interactive", 880)  # the whole interactive allowance
    assert await g.allow("scheduled")
    await _bump(g, "scheduled", 100)
    assert (await g.usage())["all"] == 980


async def test_interactive_cannot_consume_scheduled_reserve(
    redis: fakeredis.FakeAsyncRedis,
) -> None:
    g = _guard(redis, [NOW])
    # interactive cap = floor(0.98 * 1000) - 100 = 880
    await _bump(g, "interactive", 879)
    assert await g.allow("interactive")
    assert await g.reserve("interactive")
    assert not await g.allow("interactive")
    assert not await g.reserve("interactive")
    assert (await g.usage())["interactive"] == 880
    await _bump(g, "scheduled", 100)  # the scheduled allowance is still fully available


async def test_interactive_hourly_cap(redis: fakeredis.FakeAsyncRedis) -> None:
    now = [NOW]
    g = _guard(redis, now, hourly=5)
    await _bump(g, "interactive", 5)
    assert not await g.reserve("interactive")
    assert not await g.allow("interactive")
    assert await g.reserve("scheduled")  # scheduled ignores the hourly cap
    assert await redis.exists("cg:budget:interactive:2026-12-02T12") == 1
    now[0] = datetime(2026, 12, 2, 13, 0, tzinfo=UTC)
    assert await g.reserve("interactive")


async def test_reserve_is_atomic_under_concurrency(redis: fakeredis.FakeAsyncRedis) -> None:
    g = BudgetGuard(redis, 1000, 10, clock=lambda: NOW)
    results = await asyncio.gather(*(g.reserve("scheduled") for _ in range(50)))
    assert results.count(True) == 10
    assert (await g.usage())["scheduled"] == 10


async def test_budget_keys_roll_monthly(redis: fakeredis.FakeAsyncRedis) -> None:
    now = [NOW]
    g = _guard(redis, now)
    await _bump(g, "scheduled", 100)
    assert not await g.allow("scheduled")
    assert await redis.exists("cg:budget:all:2026-12", "cg:budget:scheduled:2026-12") == 2
    ttl = await redis.ttl("cg:budget:all:2026-12")
    assert 39 * 86400 < ttl <= 40 * 86400
    now[0] = datetime(2027, 1, 1, 0, 0, tzinfo=UTC)
    assert await g.allow("scheduled")
    assert await g.usage() == {"all": 0, "scheduled": 0, "interactive": 0}
