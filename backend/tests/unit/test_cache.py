import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import fakeredis
import httpx
import pytest

from app.coingecko.cache import cache_key, cached_fetch
from app.coingecko.errors import UpstreamBadRequest, UpstreamUnavailable
from app.coingecko.policies import POLICIES
from app.coingecko.ratelimit import UpstreamBudgetExceeded

T0 = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def redis() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis()


def fetcher_of(value: Any, calls: list[int]) -> Callable[[], Awaitable[Any]]:
    async def f() -> Any:
        calls.append(1)
        return value

    return f


async def test_cache_hit_skips_fetch(redis: fakeredis.FakeAsyncRedis) -> None:
    clock = Clock()
    calls: list[int] = []
    r1 = await cached_fetch(redis, "search", {"q": "a"}, fetcher_of({"x": 1}, calls), clock=clock)
    clock.now += timedelta(seconds=POLICIES["search"].fresh_ttl - 1)
    r2 = await cached_fetch(redis, "search", {"q": "a"}, fetcher_of({"x": 2}, calls), clock=clock)
    assert len(calls) == 1
    assert r1.data == r2.data == {"x": 1}
    assert not r2.stale and r2.as_of == T0
    assert await redis.ttl(cache_key("search", {"q": "a"})) == POLICIES["search"].max_stale


def test_key_is_param_order_independent() -> None:
    assert cache_key("search", {"a": 1, "b": 2}) == cache_key("search", {"b": 2, "a": 1})
    assert cache_key("search", {"a": 1}) != cache_key("search", {"a": 2})
    assert len(cache_key("search", {}).split(":")[2]) == 16


@pytest.mark.parametrize(
    "exc", [UpstreamUnavailable("x"), UpstreamBudgetExceeded("b"), httpx.ConnectError("boom")]
)
async def test_stale_within_max_age_on_failure(
    redis: fakeredis.FakeAsyncRedis, exc: Exception
) -> None:
    clock = Clock()
    await cached_fetch(redis, "search", {}, fetcher_of(1, []), clock=clock)
    clock.now += timedelta(seconds=POLICIES["search"].max_stale)

    async def boom() -> int:
        raise exc

    r = await cached_fetch(redis, "search", {}, boom, clock=clock)
    assert r.stale and r.data == 1 and r.as_of == T0


async def test_beyond_max_age_raises(redis: fakeredis.FakeAsyncRedis) -> None:
    clock = Clock()
    await cached_fetch(redis, "search", {}, fetcher_of(1, []), clock=clock)
    clock.now += timedelta(seconds=POLICIES["search"].max_stale + 1)

    async def boom() -> int:
        raise UpstreamUnavailable("search")

    with pytest.raises(UpstreamUnavailable) as ei:
        await cached_fetch(redis, "search", {}, boom, clock=clock)
    assert str(ei.value) == "search"


async def test_bad_request_not_masked_by_stale(redis: fakeredis.FakeAsyncRedis) -> None:
    clock = Clock()
    await cached_fetch(redis, "search", {}, fetcher_of(1, []), clock=clock)
    clock.now += timedelta(seconds=POLICIES["search"].fresh_ttl + 1)

    async def bad() -> int:
        raise UpstreamBadRequest("search", 400)

    with pytest.raises(UpstreamBadRequest):
        await cached_fetch(redis, "search", {}, bad, clock=clock)
    assert await redis.exists("cg:lock:" + cache_key("search", {})[3:]) == 0


async def test_lock_contention_waits_for_other_fetcher(
    redis: fakeredis.FakeAsyncRedis,
) -> None:
    clock = Clock()
    calls: list[int] = []
    key = cache_key("search", {})
    await redis.set("cg:lock:" + key[3:], "1", ex=15)

    async def sleep(_: float) -> None:
        # the lock holder finishes while we poll
        await redis.set(key, json.dumps({"data": 7, "fetched_at": clock().isoformat()}))

    r = await cached_fetch(redis, "search", {}, fetcher_of(1, calls), clock=clock, sleep=sleep)
    assert r.data == 7 and calls == []


async def test_lock_timeout_fetches_anyway(redis: fakeredis.FakeAsyncRedis) -> None:
    clock = Clock()
    calls: list[int] = []
    await redis.set("cg:lock:" + cache_key("search", {})[3:], "1", ex=15)

    async def sleep(_: float) -> None:
        return None

    r = await cached_fetch(redis, "search", {}, fetcher_of(3, calls), clock=clock, sleep=sleep)
    assert r.data == 3 and len(calls) == 1
