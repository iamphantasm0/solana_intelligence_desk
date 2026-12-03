import asyncio
import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import fakeredis
import httpx
import pytest

from app.api.limits import (
    UPSTREAM_MISS,
    current_client_ip,
    exempt_upstream_misses,
    hit,
    upstream_miss_exempt,
)
from app.coingecko.cache import cache_key, cached_fetch
from app.coingecko.errors import UpstreamBadRequest, UpstreamUnavailable
from app.coingecko.policies import POLICIES
from app.coingecko.ratelimit import ClientUpstreamQuotaExceeded, UpstreamBudgetExceeded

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


async def test_lock_timeout_never_fetches_without_lock(
    redis: fakeredis.FakeAsyncRedis,
) -> None:
    clock = Clock()
    calls: list[int] = []
    await redis.set("cg:lock:" + cache_key("search", {})[3:], "other", ex=45)

    async def sleep(_: float) -> None:
        return None

    with pytest.raises(UpstreamUnavailable):
        await cached_fetch(redis, "search", {}, fetcher_of(3, calls), clock=clock, sleep=sleep)
    assert calls == []


async def test_concurrent_callers_make_one_upstream_call(
    redis: fakeredis.FakeAsyncRedis,
) -> None:
    calls: list[int] = []

    async def slow() -> int:
        calls.append(1)
        await asyncio.sleep(0.2)
        return 42

    results = await asyncio.gather(
        *(cached_fetch(redis, "search", {"q": "x"}, slow) for _ in range(10))
    )
    assert len(calls) == 1
    assert all(r.data == 42 for r in results)


async def test_waiter_returns_stale_while_locked(redis: fakeredis.FakeAsyncRedis) -> None:
    clock = Clock()
    calls: list[int] = []
    await cached_fetch(redis, "search", {}, fetcher_of(1, []), clock=clock)
    clock.now += timedelta(seconds=POLICIES["search"].fresh_ttl + 1)
    await redis.set("cg:lock:" + cache_key("search", {})[3:], "other", ex=45)

    async def no_sleep(_: float) -> None:
        raise AssertionError("a waiter with stale data must not poll")

    r = await cached_fetch(redis, "search", {}, fetcher_of(2, calls), clock=clock, sleep=no_sleep)
    assert r.stale and r.data == 1 and calls == []


async def test_lock_not_deleted_if_owned_by_other(redis: fakeredis.FakeAsyncRedis) -> None:
    lock_key = "cg:lock:" + cache_key("search", {})[3:]

    async def steal() -> int:
        await redis.set(lock_key, "someone-else", ex=45)  # our lock "expired" mid-fetch
        return 5

    r = await cached_fetch(redis, "search", {}, steal)
    assert r.data == 5
    assert await redis.get(lock_key) == b"someone-else"


async def test_lock_ttl_is_45s_and_released(redis: fakeredis.FakeAsyncRedis) -> None:
    lock_key = "cg:lock:" + cache_key("search", {})[3:]
    seen: list[int] = []

    async def peek() -> int:
        seen.append(await redis.ttl(lock_key))
        return 1

    await cached_fetch(redis, "search", {}, peek)
    assert 40 < seen[0] <= 45
    assert await redis.exists(lock_key) == 0


async def test_404_is_negatively_cached(redis: fakeredis.FakeAsyncRedis) -> None:
    clock = Clock()
    calls: list[int] = []

    async def missing() -> int:
        calls.append(1)
        raise UpstreamBadRequest("onchain_token", 404)

    for _ in range(3):
        with pytest.raises(UpstreamBadRequest) as ei:
            await cached_fetch(redis, "onchain_token", {"m": "x"}, missing, clock=clock)
        assert ei.value.status == 404
    assert len(calls) == 1
    key = cache_key("onchain_token", {"m": "x"})
    raw = await redis.get(key)
    assert raw is not None and json.loads(raw)["not_found"] is True
    assert 590 < await redis.ttl(key) <= 600
    clock.now += timedelta(seconds=601)
    with pytest.raises(UpstreamBadRequest):
        await cached_fetch(redis, "onchain_token", {"m": "x"}, missing, clock=clock)
    assert len(calls) == 2


async def test_non_404_bad_request_not_negatively_cached(
    redis: fakeredis.FakeAsyncRedis,
) -> None:
    async def bad() -> int:
        raise UpstreamBadRequest("search", 400)

    with pytest.raises(UpstreamBadRequest):
        await cached_fetch(redis, "search", {}, bad)
    assert await redis.exists(cache_key("search", {})) == 0


async def test_force_skips_fresh_hit_but_stores(redis: fakeredis.FakeAsyncRedis) -> None:
    clock = Clock()
    calls: list[int] = []
    await cached_fetch(redis, "search", {}, fetcher_of(1, calls), clock=clock)
    r = await cached_fetch(redis, "search", {}, fetcher_of(2, calls), clock=clock, force=True)
    assert r.data == 2 and len(calls) == 2
    again = await cached_fetch(redis, "search", {}, fetcher_of(3, calls), clock=clock)
    assert again.data == 2 and len(calls) == 2


async def test_interactive_misses_charged_per_ip(redis: fakeredis.FakeAsyncRedis) -> None:
    calls: list[int] = []
    token = current_client_ip.set("203.0.113.5")
    try:
        for i in range(UPSTREAM_MISS.limit):
            await cached_fetch(
                redis, "search", {"i": i}, fetcher_of(i, calls), priority="interactive"
            )
        with pytest.raises(ClientUpstreamQuotaExceeded) as ei:
            await cached_fetch(
                redis, "search", {"i": 99}, fetcher_of(0, calls), priority="interactive"
            )
        assert ei.value.retry_after >= 1
        # fresh hits and scheduled calls are free
        await cached_fetch(redis, "search", {"i": 0}, fetcher_of(0, calls), priority="interactive")
        await cached_fetch(redis, "search", {"i": 99}, fetcher_of(0, calls), priority="scheduled")
    finally:
        current_client_ip.reset(token)
    assert len(calls) == UPSTREAM_MISS.limit + 1


async def test_quota_exceeded_serves_stale_when_available(
    redis: fakeredis.FakeAsyncRedis,
) -> None:
    clock = Clock()
    await cached_fetch(redis, "search", {}, fetcher_of(1, []), clock=clock)
    clock.now += timedelta(seconds=POLICIES["search"].fresh_ttl + 1)
    token = current_client_ip.set("203.0.113.6")
    try:
        for _ in range(UPSTREAM_MISS.limit):
            await hit(redis, UPSTREAM_MISS, "203.0.113.6")
        r = await cached_fetch(
            redis, "search", {}, fetcher_of(2, []), clock=clock, priority="interactive"
        )
    finally:
        current_client_ip.reset(token)
    assert r.stale and r.data == 1


async def miss_count(redis: fakeredis.FakeAsyncRedis, ip: str) -> int:
    keys = await redis.keys(f"rl:{UPSTREAM_MISS.name}:{ip}:*")
    values = await redis.mget(keys) if keys else []
    return sum(int(v or 0) for v in values)


async def test_exempt_misses_not_charged_to_ip(redis: fakeredis.FakeAsyncRedis) -> None:
    calls: list[int] = []
    ip_token = current_client_ip.set("203.0.113.7")
    try:
        with exempt_upstream_misses(True):
            assert upstream_miss_exempt.get() is True
            for i in range(2 * UPSTREAM_MISS.limit):
                await cached_fetch(
                    redis, "search", {"i": i}, fetcher_of(i, calls), priority="interactive"
                )
        assert await miss_count(redis, "203.0.113.7") == 0
        # the flag is gone once the block exits: the next miss is charged again
        assert upstream_miss_exempt.get() is False
        await cached_fetch(redis, "search", {"i": -1}, fetcher_of(0, calls), priority="interactive")
        assert await miss_count(redis, "203.0.113.7") == 1
    finally:
        current_client_ip.reset(ip_token)
    assert len(calls) == 2 * UPSTREAM_MISS.limit + 1


async def test_exempt_flag_reset_on_error() -> None:
    with pytest.raises(RuntimeError), exempt_upstream_misses(True):
        raise RuntimeError("boom")
    assert upstream_miss_exempt.get() is False
    with exempt_upstream_misses(False):
        assert upstream_miss_exempt.get() is False


@pytest.mark.parametrize("name", ["onchain_token", "onchain_token_pools", "onchain_pool"])
async def test_onchain_token_data_served_stale_for_two_hours(
    redis: fakeredis.FakeAsyncRedis, name: str
) -> None:
    """On-chain token and pool data keep a 60 s fresh TTL but a 2 h stale window, so a token
    page degrades to stale values instead of 'unavailable' when the upstream refuses."""
    assert (POLICIES[name].fresh_ttl, POLICIES[name].max_stale) == (60, 2 * 3600)
    clock = Clock()
    await cached_fetch(redis, name, {"m": "x"}, fetcher_of(1, []), clock=clock)
    assert await redis.ttl(cache_key(name, {"m": "x"})) == 2 * 3600

    async def refused() -> Any:
        raise UpstreamBudgetExceeded("budget")

    clock.now += timedelta(minutes=90)
    r = await cached_fetch(redis, name, {"m": "x"}, refused, clock=clock, priority="interactive")
    assert r.stale and r.data == 1 and r.as_of == T0
