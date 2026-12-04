import inspect
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import fakeredis
import httpx
import pytest
import respx
from structlog.testing import capture_logs

from app.coingecko import (
    POLICIES,
    BudgetGuard,
    CoinGeckoClient,
    RateLimiter,
    UpstreamBadRequest,
    UpstreamBudgetExceeded,
    UpstreamUnavailable,
    build_client,
)
from app.config import Settings
from tests.conftest import load_fixture

KEY = "cg-super-secret-key-123"
BASE = "https://pro-api.coingecko.com/api/v3"
NOW = datetime(2026, 12, 2, 18, 8, 44, tzinfo=UTC)
MINT = "So11111111111111111111111111111111111111112"


class Env:
    def __init__(self) -> None:
        self.now = NOW
        self.sleeps: list[float] = []
        self.redis = fakeredis.FakeAsyncRedis()
        self.settings = Settings(_env_file=None, COINGECKO_API_KEY=KEY)  # type: ignore[call-arg]
        self.http = httpx.AsyncClient()
        self.limiter = RateLimiter(
            self.redis, 1000, clock=lambda: self.now.timestamp(), sleep=self.sleep
        )
        self.budget = BudgetGuard(
            self.redis,
            self.settings.CG_MONTHLY_BUDGET,
            self.settings.CG_SCHEDULED_MONTHLY_CAP,
            clock=lambda: self.now,
        )
        self.client = CoinGeckoClient(
            self.http,
            self.settings,
            self.limiter,
            self.budget,
            self.redis,
            clock=lambda: self.now,
            sleep=self.sleep,
        )

    async def sleep(self, s: float) -> None:
        self.sleeps.append(s)
        self.now += timedelta(seconds=s)

    @property
    def month(self) -> str:
        return self.now.strftime("%Y-%m")


@pytest.fixture
async def env() -> AsyncIterator[Env]:
    e = Env()
    yield e
    await e.http.aclose()


@pytest.fixture
def mock() -> Iterator[respx.MockRouter]:
    with respx.mock(base_url=BASE, assert_all_called=False) as m:
        yield m


def throttled() -> httpx.Response:
    h = load_fixture("error_429_ping")
    return httpx.Response(429, headers=h["headers"], text=h["body"])


async def test_sends_pro_key_header(env: Env, mock: respx.MockRouter) -> None:
    route = mock.get("/ping").respond(200, json=load_fixture("ping"))
    assert await env.client.ping() is True
    assert route.calls.last.request.headers["x-cg-pro-api-key"] == KEY
    assert KEY not in str(route.calls.last.request.url)


async def test_cache_hit_skips_upstream(env: Env, mock: respx.MockRouter) -> None:
    route = mock.get("/search").respond(200, json=load_fixture("search_jup"))
    a = await env.client.search("jup")
    b = await env.client.search("jup")
    assert route.call_count == 1
    assert a.data == b.data and not b.stale
    assert route.calls.last.request.url.params["query"] == "jup"


async def test_retries_on_429_honouring_ratelimit_reset(env: Env, mock: respx.MockRouter) -> None:
    route = mock.get("/ping").mock(
        side_effect=[throttled(), httpx.Response(200, json=load_fixture("ping"))]
    )
    assert await env.client.ping("scheduled") is True
    assert route.call_count == 2
    # now = 18:08:44, x-ratelimit-reset = 18:09:00
    assert env.sleeps == [16.0]
    assert (await env.budget.usage())["all"] == 2


async def test_429_reset_sleep_capped_at_60s(env: Env, mock: respx.MockRouter) -> None:
    resp = httpx.Response(
        429, headers={"x-ratelimit-reset": "2026-12-02 19:00:00 +0000"}, text="Throttled"
    )
    mock.get("/ping").mock(side_effect=[resp, httpx.Response(200, json={})])
    await env.client.ping("scheduled")
    assert env.sleeps == [60.0]


async def test_429_without_reset_header_uses_backoff(env: Env, mock: respx.MockRouter) -> None:
    mock.get("/ping").mock(
        side_effect=[
            httpx.Response(429, text="Throttled"),
            httpx.Response(429, headers={"x-ratelimit-reset": "garbage"}, text="Throttled"),
            httpx.Response(200, json={}),
        ]
    )
    assert await env.client.ping("scheduled") is True
    assert len(env.sleeps) == 2
    assert 1.0 <= env.sleeps[0] <= 1.25
    assert 2.0 <= env.sleeps[1] <= 2.5


async def test_retries_exhausted_raises_unavailable(env: Env, mock: respx.MockRouter) -> None:
    route = mock.get("/coins/list").respond(503, text="oops")
    with pytest.raises(UpstreamUnavailable) as ei:
        await env.client.coins_list("scheduled")
    assert str(ei.value) == "coins_list"
    assert route.call_count == 4
    assert len(env.sleeps) == 3


async def test_interactive_makes_two_attempts_with_capped_sleep(
    env: Env, mock: respx.MockRouter
) -> None:
    route = mock.get("/coins/list").respond(503, text="oops")
    with pytest.raises(UpstreamUnavailable):
        await env.client.coins_list()
    assert route.call_count == 2
    assert len(env.sleeps) == 1 and env.sleeps[0] <= 2.0


async def test_interactive_429_sleep_capped_at_2s(env: Env, mock: respx.MockRouter) -> None:
    route = mock.get("/ping").mock(side_effect=[throttled(), httpx.Response(200, json={})])
    assert await env.client.ping() is True  # reset header says 16 s; interactive waits 2 s
    assert route.call_count == 2
    assert env.sleeps == [2.0]


async def test_search_cache_key_case_insensitive(env: Env, mock: respx.MockRouter) -> None:
    route = mock.get("/search").respond(200, json=load_fixture("search_jup"))
    await env.client.search("Jup  Ag")
    await env.client.search("  jup ag ")
    await env.client.search("JUP AG")
    assert route.call_count == 1
    assert route.calls.last.request.url.params["query"] == "jup ag"
    pools = mock.get("/onchain/search/pools").respond(200, json={})
    await env.client.onchain_search_pools("BONK")
    await env.client.onchain_search_pools(" bonk")
    assert pools.call_count == 1


async def test_scheduled_force_bypasses_fresh_cache(env: Env, mock: respx.MockRouter) -> None:
    route = mock.get("/coins/list").respond(200, json=[])
    await env.client.coins_list("scheduled", force=True)
    await env.client.coins_list("scheduled", force=True)
    assert route.call_count == 2
    await env.client.coins_list("interactive")  # served from what the forced call stored
    assert route.call_count == 2


async def test_transport_error_retried(env: Env, mock: respx.MockRouter) -> None:
    route = mock.get("/ping").mock(
        side_effect=[httpx.ConnectError("x"), httpx.Response(200, json={})]
    )
    assert await env.client.ping() is True
    assert route.call_count == 2


async def test_4xx_not_retried_and_not_masked_by_stale(env: Env, mock: respx.MockRouter) -> None:
    fx = load_fixture("onchain_search_pools_bonk")
    route = mock.get("/onchain/search/pools").mock(
        side_effect=[httpx.Response(200, json=fx), httpx.Response(400, json={"e": 1})]
    )
    await env.client.onchain_search_pools("bonk")
    env.now += timedelta(seconds=POLICIES["onchain_search_pools"].fresh_ttl + 1)
    with pytest.raises(UpstreamBadRequest) as ei:
        await env.client.onchain_search_pools("bonk")
    assert ei.value.status == 400
    assert route.call_count == 2
    assert env.sleeps == []


async def test_serves_stale_within_max_age(env: Env, mock: respx.MockRouter) -> None:
    fx = load_fixture("onchain_trending_pools")
    mock.get("/onchain/networks/solana/trending_pools").mock(
        side_effect=[httpx.Response(200, json=fx)] + [httpx.Response(500)] * 4
    )
    first = await env.client.trending_pools()
    env.now += timedelta(seconds=POLICIES["trending_pools"].max_stale - 100)
    again = await env.client.trending_pools()
    assert again.stale and again.data == first.data
    assert again.as_of == first.as_of


async def test_stale_beyond_max_age_not_served(env: Env, mock: respx.MockRouter) -> None:
    fx = load_fixture("onchain_trending_pools")
    mock.get("/onchain/networks/solana/trending_pools").mock(
        side_effect=[httpx.Response(200, json=fx)] + [httpx.Response(500)] * 4
    )
    await env.client.trending_pools()
    env.now += timedelta(seconds=POLICIES["trending_pools"].max_stale + 1)
    with pytest.raises(UpstreamUnavailable):
        await env.client.trending_pools()


async def test_multi_rejects_more_than_50(env: Env, mock: respx.MockRouter) -> None:
    route = mock.get(url__regex=r".*").respond(200, json={})
    with pytest.raises(ValueError):
        await env.client.onchain_tokens_multi([f"a{i}" for i in range(51)])
    with pytest.raises(ValueError):
        await env.client.coins_markets_ids([f"a{i}" for i in range(51)])
    assert route.call_count == 0
    await env.client.onchain_tokens_multi([MINT] * 50)
    assert route.call_count == 1


async def test_budget_refusal_raises_without_http_call(env: Env, mock: respx.MockRouter) -> None:
    route = mock.get(url__regex=r".*").respond(200, json={})
    cap = int(0.98 * env.settings.CG_MONTHLY_BUDGET) - env.settings.CG_SCHEDULED_MONTHLY_CAP
    await env.redis.set(f"cg:budget:interactive:{env.month}", cap)
    with pytest.raises(UpstreamUnavailable):  # nothing cached: surfaces as unavailable
        await env.client.search("x")
    with pytest.raises(UpstreamBudgetExceeded):
        await env.client._get("search", "/search", None, "interactive")
    assert await env.client.ping() is False
    assert route.call_count == 0


async def test_scheduled_cap_refuses_scheduled_only(env: Env, mock: respx.MockRouter) -> None:
    route = mock.get(url__regex=r".*").respond(200, json={})
    await env.redis.set(f"cg:budget:scheduled:{env.month}", env.settings.CG_SCHEDULED_MONTHLY_CAP)
    with pytest.raises(UpstreamUnavailable):
        await env.client.coins_list(priority="scheduled")
    await env.client.coins_list(priority="interactive")
    assert route.call_count == 1


async def test_request_params_match_endpoint_map(env: Env, mock: respx.MockRouter) -> None:
    route = mock.get(url__regex=r".*").respond(200, json={})
    await env.client.market_chart_daily_baseline("solana")
    p = route.calls.last.request.url.params
    assert (p["vs_currency"], p["days"], p["interval"]) == ("usd", "8", "daily")
    await env.client.pool_ohlcv_hour("pool1")
    p = route.calls.last.request.url.params
    assert (p["aggregate"], p["limit"], p["currency"]) == ("1", "100", "usd")
    await env.client.coins_markets_category()
    p = route.calls.last.request.url.params
    assert p["category"] == "solana-ecosystem" and p["price_change_percentage"] == "24h,7d"
    await env.client.onchain_tokens_multi([MINT, "b"])
    r = route.calls.last.request
    assert r.url.path.endswith(f"/tokens/multi/{MINT},b")
    assert r.url.params["include"] == "top_pools"


async def test_coins_markets_ids_requests_7d_change(env: Env, mock: respx.MockRouter) -> None:
    route = mock.get(url__regex=r".*").respond(200, json={})
    await env.client.coins_markets_ids(["solana"])
    p = route.calls.last.request.url.params
    assert p["ids"] == "solana" and p["price_change_percentage"] == "24h,7d"


Case = tuple[tuple[Any, ...], dict[str, Any], str]
CALLS: dict[str, list[Case]] = {
    "coins_list": [((), {}, "coins_list")],
    "coins_markets_category": [((), {}, "coins_markets_category")],
    "coins_markets_ids": [((["solana"],), {}, "coins_markets_ids")],
    "coins_markets_category_members": [(("stablecoins", 2), {}, "coins_markets_category_members")],
    "onchain_tokens_multi": [
        (([MINT],), {}, "onchain_tokens_multi"),
        (([MINT],), {"watch": True}, "onchain_tokens_multi_watch"),
    ],
    "market_chart": [
        (("solana", 1), {}, "market_chart_1d"),
        (("solana", 7), {}, "market_chart_long"),
        (("solana", 365), {}, "market_chart_long"),
    ],
    "market_chart_daily_baseline": [(("solana",), {}, "market_chart_daily_baseline")],
    "coin_detail": [(("solana",), {}, "coin_detail")],
    "trending_pools": [((), {}, "trending_pools")],
    "onchain_token": [((MINT,), {}, "onchain_token")],
    "onchain_token_info": [((MINT,), {}, "onchain_token_info")],
    "onchain_token_pools": [((MINT,), {}, "onchain_token_pools")],
    "onchain_pool": [(("p",), {}, "onchain_pool")],
    "pool_ohlcv_hour": [(("p",), {}, "pool_ohlcv_hour")],
    "pool_ohlcv_day": [(("p",), {}, "pool_ohlcv_day")],
    "onchain_token_trades": [((MINT,), {}, "onchain_token_trades")],
    "token_top_traders": [((MINT,), {}, "token_top_traders")],
    "token_top_holders": [((MINT,), {}, "token_top_holders")],
    "wallet_trades": [(("w",), {}, "wallet_trades")],
    "wallet_pnl": [(("w",), {}, "wallet_pnl")],
    "onchain_pool_composition": [(("p",), {}, "onchain_pool_composition")],
    "search": [(("q",), {}, "search")],
    "onchain_search_pools": [(("q",), {}, "onchain_search_pools")],
}


async def test_policies_cover_every_client_method(env: Env, mock: respx.MockRouter) -> None:
    public = {
        n
        for n, f in inspect.getmembers(CoinGeckoClient, inspect.isfunction)
        if not n.startswith("_") and inspect.iscoroutinefunction(f)
    }
    # ping is uncached; peek_* read the cache only and never call upstream.
    assert public - {"ping", "peek_onchain_token_pools"} == set(CALLS)
    mock.get(url__regex=r".*").respond(200, json={})
    used: set[str] = set()
    for method, cases in CALLS.items():
        for args, kw, policy in cases:
            await env.redis.flushall()
            await getattr(env.client, method)(*args, **kw)
            keys = [k.decode() async for k in env.redis.scan_iter("cg:*")]
            assert any(k.startswith(f"cg:{policy}:") for k in keys), (method, policy, keys)
            used.add(policy)
    # jupiter_quote belongs to JupiterClient (tests/unit/test_jupiter_client.py).
    assert used == set(POLICIES) - {"jupiter_quote"}
    await env.redis.flushall()
    await env.client.ping()
    keys = [k.decode() async for k in env.redis.scan_iter("cg:*")]
    hour = env.now.strftime("%Y-%m-%dT%H")
    assert sorted(keys) == [
        f"cg:budget:all:{env.month}",
        f"cg:budget:interactive:{env.month}",
        f"cg:budget:interactive:{hour}",
        "cg:ratelimit",
    ]


async def test_key_never_in_error_response(env: Env, mock: respx.MockRouter) -> None:
    mock.get("/coins/list").respond(500, text=f"echo {KEY}")  # even an echoing upstream
    mock.get("/search").respond(400, text=f"echo {KEY}")
    mock.get("/ping").mock(side_effect=httpx.ConnectError("down"))
    errors: list[BaseException] = []
    with capture_logs() as logs:
        for call in (
            lambda: env.client.coins_list(),
            lambda: env.client.search("x"),
            lambda: env.client.ping(),
        ):
            try:
                await call()
            except Exception as e:
                errors.append(e)
        await env.redis.set(f"cg:budget:interactive:{env.month}", 10**9)
        with pytest.raises(UpstreamBudgetExceeded) as bi:
            await env.client._get("x", "/x", None, "interactive")
        errors.append(bi.value)
    assert {type(e) for e in errors} >= {UpstreamUnavailable, UpstreamBadRequest}
    for e in errors:
        assert KEY not in str(e) and KEY not in repr(e) and KEY not in repr(e.args)
    assert logs
    assert KEY not in repr(logs)
    allowed = {"event", "log_level", "endpoint", "status", "elapsed_ms", "priority"}
    assert all(set(entry) <= allowed for entry in logs)
    assert KEY not in repr(env.client) and KEY not in repr(env.settings)
    assert not [k async for k in env.redis.scan_iter("*") if KEY in k.decode()]


async def test_build_client(env: Env) -> None:
    assert isinstance(build_client(env.settings, env.redis, env.http), CoinGeckoClient)
