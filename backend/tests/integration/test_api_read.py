import os
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import base58
import fakeredis
import httpx
import pytest
import respx
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.limits import UPSTREAM_MISS, RateLimit, rate_limited, read_rate_limit
from app.coingecko import CoinGeckoClient, get_coingecko
from app.db import get_session
from app.domain.schemas import MarketQuote, OnchainStats
from app.main import create_app
from app.models import Token, TokenTracking
from app.redis import get_redis
from app.services import tracked
from tests.conftest import load_fixture
from tests.support import BASE, WSOL, make_client, market_row, mint

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]

JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
JUP_ID = "jupiter-exchange-solana"
WARREN = "F48FcVZSX7yj17mN8ig4GQKY6gM4QK3gzRgxTrTegam4"
WARREN_POOL = "3xwCGDWimy9xYBiWBbjwfhsSMsVbVdGMFeapBBbve391"
POOL = "uuWsyu7hG5dxzjtMNeh9U3SCsh2uDLEnprh59DQxwmm"
OC = f"{BASE}/onchain/networks/solana"


@dataclass
class Env:
    app: FastAPI
    http: AsyncClient
    redis: fakeredis.FakeAsyncRedis
    session: AsyncSession
    cg: CoinGeckoClient


async def _no_sleep(_: float) -> None:
    return None


@pytest.fixture
async def env(session: AsyncSession) -> AsyncIterator[Env]:
    cg, redis, _settings, http = make_client()
    cg._sleep = _no_sleep
    app = create_app()

    async def _session() -> AsyncIterator[AsyncSession]:
        yield session

    async def _redis() -> Any:
        return redis

    async def _cg() -> CoinGeckoClient:
        return cg

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[get_redis] = _redis
    app.dependency_overrides[get_coingecko] = _cg
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield Env(app, c, redis, session, cg)
    await http.aclose()


@dataclass
class Spec:
    mint: str
    symbol: str
    rank: int
    change: float | None = 1.0
    liq: float | None = 1_000_000
    vol: float | None = 1e6
    mcap: float | None = 1e9


async def seed_core(
    env: Env, specs: Sequence[Spec], *, built_at: datetime | None = None
) -> datetime:
    built_at = built_at or datetime.now(UTC)
    for s in specs:
        env.session.add(
            Token(
                mint=s.mint,
                coingecko_id=f"id-{s.symbol.lower()}",
                symbol=s.symbol,
                name=s.symbol.title(),
                tracking=TokenTracking.core,
                market_cap_rank=s.rank,
            )
        )
    await env.session.flush()
    market = {
        s.mint: MarketQuote(
            coingecko_id=f"id-{s.symbol.lower()}",
            price_usd=1.0,
            market_cap_usd=s.mcap,
            volume_24h_usd=s.vol,
            change_24h_pct=s.change,
        ).model_dump()
        for s in specs
    }
    onchain = {
        s.mint: OnchainStats(liquidity_usd=s.liq, volume_24h_usd=5.0).model_dump()
        for s in specs
        if s.liq is not None
    }
    await tracked._write(env.redis, "core", "market", built_at, market)
    await tracked._write(env.redis, "core", "onchain", built_at, onchain)
    return built_at


async def seed_core_age(env: Env, built_at: datetime) -> None:
    quote = MarketQuote(coingecko_id="x", price_usd=1.0).model_dump()
    await tracked._write(env.redis, "core", "market", built_at, {WSOL: quote})


def seed_specs() -> list[Spec]:
    return [
        Spec(WSOL, "SOL", 1, change=2.0, vol=5e9, mcap=9e10),
        Spec(mint(1), "AAA", 2, change=50.0, liq=10_000, vol=3e6, mcap=5e8),  # low liquidity
        Spec(mint(2), "BBB", 3, change=10.0, liq=100_000, vol=2e6, mcap=4e8),
        Spec(mint(3), "CCC", 4, change=-20.0, liq=200_000, vol=None, mcap=3e8),
        Spec(mint(4), "DDD", 5, change=-5.0, liq=300_000, vol=9e6, mcap=None),
        Spec(mint(5), "EEE", 6, change=90.0, liq=None, vol=1e6, mcap=1e8),  # no on-chain row
        Spec(mint(6), "FFF", 7, change=None, liq=500_000, vol=4e6, mcap=2e8),
    ]


def mock_trending(router: respx.MockRouter, status: int = 200) -> respx.Route:
    body = load_fixture("onchain_trending_pools") if status == 200 else {"error": "x"}
    return router.get(f"{OC}/trending_pools").mock(return_value=Response(status, json=body))


async def test_overview_shape(env: Env) -> None:
    await seed_core(env, seed_specs())
    with respx.mock(assert_all_called=False) as router:
        mock_trending(router)
        r = await env.http.get("/api/v1/overview")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "public, max-age=30"
    body = r.json()
    assert set(body) == {
        "sol",
        "ecosystem",
        "gainers",
        "losers",
        "unusual_volume",
        "trending_pools",
        "as_of",
        "stale",
    }
    assert body["sol"]["data"]["mint"] == WSOL
    assert body["sol"]["data"]["market"]["price_usd"] == 1.0
    assert body["sol"]["data"]["onchain"]["liquidity_usd"] is None  # base asset: suppressed
    assert body["sol"]["data"]["onchain"]["volume_24h_usd"] == 5.0
    eco = body["ecosystem"]["data"]
    assert eco["tracked_tokens"] == 7
    assert eco["total_volume_24h_usd"] == pytest.approx(5e9 + 3e6 + 2e6 + 9e6 + 1e6 + 4e6)
    assert (eco["advancers"], eco["decliners"]) == (4, 2)
    assert eco["median_change_24h_pct"] == pytest.approx(6.0)
    assert body["unusual_volume"] == {
        "data": None,
        "reason": "indicators_pending",
        "as_of": None,
        "stale": False,
    }
    assert len(body["trending_pools"]["data"]) == 5
    assert body["trending_pools"]["reason"] is None
    assert body["stale"] is False and body["as_of"] is not None


async def test_gainers_exclude_low_liquidity(env: Env) -> None:
    await seed_core(env, seed_specs())
    with respx.mock(assert_all_called=False) as router:
        mock_trending(router)
        body = (await env.http.get("/api/v1/overview")).json()
    gainers = [t["symbol"] for t in body["gainers"]["data"]]
    losers = [t["symbol"] for t in body["losers"]["data"]]
    # AAA (+50, $10k liquidity), EEE (+90, no on-chain row) and FFF (no change) never qualify
    # SOL is exempt from the floor; gainers keep only change > 0 and losers only < 0.
    assert gainers == ["BBB", "SOL"]
    assert losers == ["CCC", "DDD"]


async def test_gainers_and_losers_respect_sign(env: Env) -> None:
    specs = [
        Spec(mint(1), "UP1", 2, change=5.0),
        Spec(mint(2), "UP2", 3, change=1.0),
        Spec(mint(3), "ZRO", 4, change=0.0),
        Spec(mint(4), "DN1", 5, change=-3.0),
        Spec(mint(5), "DN2", 6, change=-0.5),
    ]
    await seed_core(env, specs)
    with respx.mock(assert_all_called=False) as router:
        mock_trending(router)
        body = (await env.http.get("/api/v1/overview")).json()
    assert [t["symbol"] for t in body["gainers"]["data"]] == ["UP1", "UP2"]
    assert [t["symbol"] for t in body["losers"]["data"]] == ["DN1", "DN2"]


async def test_sol_onchain_liquidity_suppressed(env: Env) -> None:
    await seed_core(env, seed_specs())
    with respx.mock(assert_all_called=False) as router:
        mock_trending(router)
        ov = (await env.http.get("/api/v1/overview")).json()
        rows = (await env.http.get("/api/v1/tokens")).json()["items"]
    assert ov["sol"]["data"]["onchain"]["liquidity_usd"] is None
    assert ov["sol"]["data"]["onchain"]["top_pool"] is None
    assert ov["sol"]["data"]["onchain"]["volume_24h_usd"] == 5.0
    sol_row = next(r for r in rows if r["mint"] == WSOL)
    assert sol_row["onchain"]["liquidity_usd"] is None
    other = next(r for r in rows if r["symbol"] == "BBB")
    assert other["onchain"]["liquidity_usd"] == 100_000


async def test_sol_token_detail_onchain_suppressed(env: Env) -> None:
    env.session.add(Token(mint=WSOL, symbol="SOL", name="Solana", tracking=TokenTracking.none))
    await env.session.flush()
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{OC}/tokens/{WSOL}").mock(
            return_value=Response(200, json=load_fixture("onchain_token_sol_top_pools"))
        )
        r = await env.http.get(f"/api/v1/tokens/{WSOL}")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["onchain"]["liquidity_usd"] is None and d["onchain"]["top_pool"] is None
    assert d["onchain"]["price_usd"] is not None and d["onchain"]["volume_24h_usd"] is not None
    assert (
        "On-chain liquidity is not meaningful for SOL, the base asset of most Solana pools"
        in d["notices"]
    )


async def test_overview_sections_unavailable_when_rows_too_old(env: Env) -> None:
    old = datetime.now(UTC) - timedelta(hours=1)
    await seed_core(env, seed_specs(), built_at=old)
    with respx.mock(assert_all_called=False) as router:
        mock_trending(router)
        r = await env.http.get("/api/v1/overview")
    assert r.status_code == 200
    body = r.json()
    for name in ("sol", "ecosystem", "gainers", "losers"):
        sec = body[name]
        assert sec["data"] is None and sec["reason"] == "data_unavailable"
        assert datetime.fromisoformat(sec["as_of"]) == old
    assert body["trending_pools"]["data"] is not None
    assert datetime.fromisoformat(body["as_of"]) == old


async def test_section_failure_degrades_not_503(env: Env) -> None:
    await seed_core(env, seed_specs())
    with respx.mock(assert_all_called=False) as router:
        route = mock_trending(router, 500)
        r = await env.http.get("/api/v1/overview")
    assert route.call_count >= 1
    assert r.status_code == 200
    body = r.json()
    assert body["trending_pools"]["data"] is None
    assert body["trending_pools"]["reason"] == "data_unavailable"
    assert body["sol"]["data"] is not None


async def test_tokens_sort_by_volume_desc(env: Env) -> None:
    await seed_core(env, seed_specs())
    r = await env.http.get("/api/v1/tokens", params={"sort": "volume_24h", "per_page": 5})
    assert r.status_code == 200
    body = r.json()
    assert [t["symbol"] for t in body["items"]] == ["SOL", "DDD", "FFF", "AAA", "BBB"]
    assert (body["page"], body["per_page"], body["total"]) == (1, 5, 7)
    r2 = await env.http.get(
        "/api/v1/tokens", params={"sort": "volume_24h", "per_page": 5, "page": 2}
    )
    assert [t["symbol"] for t in r2.json()["items"]] == ["EEE", "CCC"]  # null volume last
    asc = await env.http.get("/api/v1/tokens", params={"sort": "volume_24h", "order": "asc"})
    syms = [t["symbol"] for t in asc.json()["items"]]
    assert syms[0] == "EEE" and syms[-1] == "CCC"  # nulls still last when ascending
    chg = await env.http.get("/api/v1/tokens", params={"sort": "change_24h"})
    syms = [t["symbol"] for t in chg.json()["items"]]
    assert syms[0] == "EEE" and syms[-1] == "FFF"
    mc = (await env.http.get("/api/v1/tokens")).json()["items"]  # default market_cap desc
    assert mc[0]["symbol"] == "SOL" and mc[-1]["symbol"] == "DDD"


async def test_pagination_bounds(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        for q in (
            {"per_page": 10000},
            {"page": 0},
            {"per_page": 0},
            {"sort": "volume_vs_median"},
            {"order": "sideways"},
        ):
            r = await env.http.get("/api/v1/tokens", params=q)
            assert r.status_code == 422, q
        assert router.calls.call_count == 0


@pytest.fixture
def jup_token() -> Token:
    return Token(
        mint=JUP, coingecko_id=JUP_ID, symbol="JUP", name="Jupiter", tracking=TokenTracking.none
    )


async def test_token_detail_listed(env: Env, jup_token: Token) -> None:
    env.session.add(jup_token)
    await env.session.flush()
    row = market_row(JUP_ID, 80)
    row["current_price"] = 0.2385
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{BASE}/coins/{JUP_ID}").mock(
            return_value=Response(200, json=load_fixture("coins_id_jupiter"))
        )
        router.get(f"{BASE}/coins/markets").mock(return_value=Response(200, json=[row]))
        router.get(f"{OC}/tokens/{JUP}").mock(
            return_value=Response(200, json=load_fixture("onchain_token_jup"))
        )
        r = await env.http.get(f"/api/v1/tokens/{JUP}")
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "public, max-age=30"
    b = r.json()
    assert b["meta"]["mint"] == JUP and b["meta"]["coingecko_id"] == JUP_ID
    assert b["meta"]["symbol"] == "JUP" and b["meta"]["name"] == "Jupiter"
    assert b["meta"]["image_url"]
    assert 0 < len(b["meta"]["description"]) <= 600
    assert "<" not in b["meta"]["description"]
    assert b["meta"]["categories"][0] == "Decentralized Exchange (DEX)"
    assert b["market"]["price_usd"] == 0.2385
    assert b["onchain"]["liquidity_usd"] == pytest.approx(3514488.5666849)
    assert b["indicators"] == {}
    assert b["notices"] == []
    links = b["links"]
    assert links["explorer_solscan"] == f"https://solscan.io/token/{JUP}"
    assert links["geckoterminal"] == f"https://www.geckoterminal.com/solana/tokens/{JUP}"
    assert links["coingecko"] == f"https://www.coingecko.com/en/coins/{JUP_ID}"
    assert links["twitter"] == "https://x.com/JupiterExchange"
    assert links["telegram"] == "https://t.me/jup_marketing"
    assert links["homepage"] is None  # JUP's homepage list is empty
    assert b["as_of"] is not None and b["stale"] is False


async def test_token_detail_onchain_only(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        route = router.get(f"{OC}/tokens/{WARREN}").mock(
            return_value=Response(200, json=load_fixture("onchain_token_onchain_only"))
        )
        r = await env.http.get(f"/api/v1/tokens/{WARREN}")
        coin_calls = [c for c in router.calls if "/coins/" in c.request.url.path]
    assert r.status_code == 200, r.text
    assert coin_calls == []
    assert route.call_count == 1  # resolve_mint and the detail share the cached response
    b = r.json()
    assert b["market"] is None
    assert "Market-cap data not available from CoinGecko" in b["notices"]
    assert b["onchain"]["liquidity_usd"] == pytest.approx(81148.27006)
    assert b["meta"]["coingecko_id"] is None and b["meta"]["symbol"] == "Warren"
    assert b["links"]["coingecko"] is None
    assert b["links"]["explorer_solscan"].endswith(WARREN)


async def test_token_detail_degrades_per_part(env: Env, jup_token: Token) -> None:
    env.session.add(jup_token)
    await env.session.flush()
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{BASE}/coins/{JUP_ID}").mock(return_value=Response(500, text="boom"))
        router.get(f"{BASE}/coins/markets").mock(return_value=Response(500, text="boom"))
        router.get(f"{OC}/tokens/{JUP}").mock(
            return_value=Response(200, json=load_fixture("onchain_token_jup"))
        )
        r = await env.http.get(f"/api/v1/tokens/{JUP}")
    assert r.status_code == 200
    b = r.json()
    assert b["market"] is None and b["onchain"] is not None
    assert "Market-cap data not available from CoinGecko" in b["notices"]
    assert b["meta"]["symbol"] == "JUP"  # falls back to registry metadata


@pytest.mark.parametrize(
    "bad",
    [
        "notamint",
        "🚀🚀🚀🚀🚀🚀🚀🚀🚀🚀",
        base58.b58encode(bytes([7]) * 31).decode(),
        "0" * 40,
        "a" * 100,
    ],
)
async def test_token_detail_invalid_mint_422(env: Env, bad: str) -> None:
    with respx.mock(assert_all_called=False) as router:
        for suffix in ("", "/chart", "/pools"):
            r = await env.http.get(f"/api/v1/tokens/{bad}{suffix}")
            assert r.status_code == 422, suffix
        assert (await env.http.get(f"/api/v1/pools/{bad}")).status_code == 422
        assert (await env.http.get(f"/api/v1/pools/{bad}/ohlcv")).status_code == 422
        assert router.calls.call_count == 0


async def test_token_detail_unknown_mint_404(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{OC}/tokens/{WARREN}").mock(return_value=Response(404, json={"error": "x"}))
        r = await env.http.get(f"/api/v1/tokens/{WARREN}")
    assert r.status_code == 404
    assert r.json() == {"error": "not_found"}


def with_volume(fixture: dict[str, Any]) -> dict[str, Any]:
    lst = fixture["data"]["attributes"]["ohlcv_list"]
    fixture["data"]["attributes"]["ohlcv_list"] = [[*c[:5], 100.0 + i] for i, c in enumerate(lst)]
    return fixture


def many_candles(step_s: int, n: int) -> dict[str, Any]:
    newest = 1796230800
    lst = [[newest - i * step_s, 1.0, 2.0, 0.5, 10.0 + i, 7.0 + i] for i in range(n)]
    return {"data": {"attributes": {"ohlcv_list": lst}}}


async def test_chart_source_switches_to_onchain(env: Env, jup_token: Token) -> None:
    env.session.add(jup_token)
    await env.session.flush()
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{BASE}/coins/{JUP_ID}/market_chart").mock(
            return_value=Response(
                200, json=load_fixture("market_chart_jupiter-exchange-solana_8d_daily")
            )
        )
        listed = await env.http.get(f"/api/v1/tokens/{JUP}/chart", params={"days": 7})
    assert listed.status_code == 200, listed.text
    lb = listed.json()
    assert lb["source"] == "coingecko_market_chart"
    assert lb["market_caps"] and lb["prices"] and lb["volumes"]
    assert all(isinstance(p[0], int) for p in lb["prices"])

    with respx.mock(assert_all_called=False) as router:
        router.get(f"{OC}/tokens/{WARREN}").mock(
            return_value=Response(200, json=load_fixture("onchain_token_onchain_only"))
        )
        hour = router.get(f"{OC}/pools/{WARREN_POOL}/ohlcv/hour").mock(
            return_value=Response(200, json=many_candles(3600, 100))
        )
        day = router.get(f"{OC}/pools/{WARREN_POOL}/ohlcv/day").mock(
            return_value=Response(200, json=many_candles(86400, 30))
        )
        one = await env.http.get(f"/api/v1/tokens/{WARREN}/chart", params={"days": 1})
        seven = await env.http.get(f"/api/v1/tokens/{WARREN}/chart", params={"days": 7})
        bad = await env.http.get(f"/api/v1/tokens/{WARREN}/chart", params={"days": 5})
    assert (hour.call_count, day.call_count) == (1, 1)
    ob = one.json()
    assert ob["source"] == "onchain_pool_ohlcv" and ob["market_caps"] is None
    assert len(ob["prices"]) == 24  # sliced to 1 day, hourly
    ts = [p[0] for p in ob["prices"]]
    assert ts == sorted(ts) and ts[-1] == 1796230800 * 1000  # ascending, unix ms
    assert ob["prices"][-1][1] == 10.0  # close of the newest candle
    assert ob["volumes"][-1] == [1796230800 * 1000, 7.0]
    assert len(seven.json()["prices"]) == 7
    assert bad.status_code == 422


async def test_token_pools_sorted_by_reserve(env: Env) -> None:
    env.session.add(Token(mint=WARREN, symbol="Warren", name="W", tracking=TokenTracking.none))
    await env.session.flush()
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{OC}/tokens/{WARREN}/pools").mock(
            return_value=Response(200, json=load_fixture("onchain_token_pools_onchain_only"))
        )
        r = await env.http.get(f"/api/v1/tokens/{WARREN}/pools")
    assert r.status_code == 200
    pools = r.json()
    assert len(pools) == 5
    reserves = [p["reserve_usd"] for p in pools]
    assert reserves == sorted(reserves, reverse=True)
    assert pools[0]["address"] == WARREN_POOL


async def test_pool_detail(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{OC}/pools/{POOL}").mock(
            return_value=Response(200, json=load_fixture("onchain_pool_include"))
        )
        router.get(f"{OC}/pools/{POOL}/ohlcv/hour").mock(
            return_value=Response(200, json=with_volume(load_fixture("onchain_pool_ohlcv_hour")))
        )
        r = await env.http.get(f"/api/v1/pools/{POOL}")
        o = await env.http.get(f"/api/v1/pools/{POOL}/ohlcv")
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["address"] == POOL and b["name"] == "MONERO / SOL"
    assert b["dex"] == "raydium-clmm"
    assert (b["base_symbol"], b["quote_symbol"]) == ("MONERO", "SOL")
    assert b["as_of"] is not None
    assert o.status_code == 200
    s = o.json()
    assert s["source"] == "onchain_pool_ohlcv" and s["market_caps"] is None
    assert len(s["prices"]) == 5
    assert [p[0] for p in s["prices"]] == sorted(p[0] for p in s["prices"])
    assert s["volumes"][-1][1] == 100.0  # the newest candle carried 100 before reversing


async def test_pool_404_upstream_is_404(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{OC}/pools/{POOL}").mock(return_value=Response(404, json={"x": 1}))
        r = await env.http.get(f"/api/v1/pools/{POOL}")
    assert r.status_code == 404 and r.json() == {"error": "not_found"}


async def test_read_rate_limit_429(env: Env) -> None:
    env.app.dependency_overrides[read_rate_limit] = rate_limited(RateLimit("read", 2, 60, "ip"))
    await seed_core(env, seed_specs())
    with respx.mock(assert_all_called=False) as router:
        mock_trending(router)
        codes = [(await env.http.get("/api/v1/overview")).status_code for _ in range(3)]
        limited = await env.http.get("/api/v1/tokens")
    assert codes == [200, 200, 429]
    assert limited.status_code == 429
    assert limited.json() == {"error": "rate_limited"}
    assert int(limited.headers["retry-after"]) >= 1


async def test_random_mints_capped_per_ip(env: Env) -> None:
    mints = [base58.b58encode(os.urandom(32)).decode() for _ in range(50)]
    with respx.mock(assert_all_called=False) as router:
        route = router.get(url__regex=rf"^{OC}/tokens/.+").mock(
            return_value=Response(404, json={"error": "x"})
        )
        codes = [(await env.http.get(f"/api/v1/tokens/{m}")).status_code for m in mints]
        limited = await env.http.get(f"/api/v1/tokens/{mints[-1]}")
    assert route.call_count <= UPSTREAM_MISS.limit + 3
    assert codes.count(404) == UPSTREAM_MISS.limit
    assert codes.count(429) == len(mints) - UPSTREAM_MISS.limit
    assert limited.status_code == 429 and limited.json() == {"error": "rate_limited"}
    assert int(limited.headers["retry-after"]) >= 1


async def test_unknown_mint_second_request_served_from_negative_cache(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        route = router.get(f"{OC}/tokens/{WARREN}").mock(
            return_value=Response(404, json={"error": "x"})
        )
        first = await env.http.get(f"/api/v1/tokens/{WARREN}")
        second = await env.http.get(f"/api/v1/tokens/{WARREN}")
    assert (first.status_code, second.status_code) == (404, 404)
    assert route.call_count == 1


async def test_sol_pools_suppressed(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        route = router.get(url__regex=r".*").mock(return_value=Response(200, json={"data": []}))
        r = await env.http.get(f"/api/v1/tokens/{WSOL}/pools")
    assert r.status_code == 200 and r.json() == []
    assert route.call_count == 0


async def test_tokens_page_carries_as_of_and_stale(env: Env) -> None:
    built_at = await seed_core(env, seed_specs(), built_at=datetime.now(UTC) - timedelta(minutes=1))
    body = (await env.http.get("/api/v1/tokens", params={"per_page": 3})).json()
    assert datetime.fromisoformat(body["as_of"]) == built_at
    assert body["stale"] is False
    old = datetime.now(UTC) - timedelta(minutes=20)
    await seed_core_age(env, old)
    body = (await env.http.get("/api/v1/tokens")).json()
    assert datetime.fromisoformat(body["as_of"]) == old and body["stale"] is True
    await env.redis.flushall()
    empty = (await env.http.get("/api/v1/tokens")).json()
    assert empty["as_of"] is None


SECRET_BODY = "SECRET-UPSTREAM-BODY test-key"


async def test_upstream_error_body_never_leaked(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        pool = router.get(f"{OC}/pools/{POOL}")
        pool.mock(return_value=Response(400, text=SECRET_BODY))
        bad = await env.http.get(f"/api/v1/pools/{POOL}")
        pool.mock(return_value=Response(500, text=SECRET_BODY))
        down = await env.http.get(f"/api/v1/pools/{POOL}")
        router.get(f"{OC}/pools/{POOL}/ohlcv/hour").mock(
            side_effect=httpx.ConnectError(SECRET_BODY)
        )
        net = await env.http.get(f"/api/v1/pools/{POOL}/ohlcv")
    assert (bad.status_code, bad.json()) == (502, {"error": "upstream_error"})
    assert (down.status_code, down.json()) == (503, {"error": "upstream_unavailable"})
    assert (net.status_code, net.json()) == (503, {"error": "upstream_unavailable"})
    for resp in (bad, down, net):
        assert "SECRET" not in resp.text and "test-key" not in resp.text
