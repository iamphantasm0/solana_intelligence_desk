import os
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import base58
import fakeredis
import httpx
import pytest
import respx
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.limits import (
    UPSTREAM_MISS,
    RateLimit,
    rate_limited,
    read_rate_limit,
    upstream_miss_exempt,
)
from app.coingecko import CoinGeckoClient, build_client, get_coingecko
from app.config import Settings
from app.db import get_session
from app.domain.schemas import MarketQuote, OnchainStats
from app.jupiter import JupiterClient, build_jupiter_client, get_jupiter
from app.main import create_app
from app.models import BaselineSource, Token, TokenTracking, VolumeBaseline
from app.redis import get_redis
from app.services import tracked
from app.services.baselines import refresh_baselines
from tests.conftest import load_fixture
from tests.support import BASE, WSOL, make_client, make_settings, market_row, mint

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
    jup = build_jupiter_client(
        Settings(_env_file=None, COINGECKO_API_KEY="cg", JUPITER_API_KEY="j"),
        redis,
        httpx.AsyncClient(),
    )
    jup._sleep = _no_sleep

    async def _jup() -> JupiterClient:
        return jup

    app.dependency_overrides[get_jupiter] = _jup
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
        "insights",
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
    assert body["unusual_volume"]["data"] == []  # no baselines yet: an answer, not unavailable
    assert body["unusual_volume"]["reason"] is None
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
            {"sort": "bogus"},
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
        router.get(f"{OC}/tokens/{JUP}/pools").mock(
            return_value=Response(200, json=load_fixture("onchain_token_pools_sol"))
        )
        router.get(f"{BASE}/coins/{JUP_ID}/market_chart").mock(
            return_value=Response(
                200, json=load_fixture("market_chart_jupiter-exchange-solana_8d_daily")
            )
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
    assert set(b["indicators"]) == {
        "volume_vs_median",
        "dex_volume_to_liquidity",
        "top_pool_share",
        "buy_sell_ratio",
    }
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
        router.get(f"{OC}/tokens/{WARREN}/pools").mock(
            return_value=Response(200, json=load_fixture("onchain_token_pools_onchain_only"))
        )
        router.get(f"{OC}/pools/{WARREN_POOL}/ohlcv/day").mock(
            return_value=Response(200, json=many_candles(86400, 30))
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
        router.get(f"{OC}/tokens/{JUP}/pools").mock(return_value=Response(500, text="boom"))
        router.get(f"{BASE}/coins/{JUP_ID}/market_chart").mock(
            return_value=Response(500, text="boom")
        )
        r = await env.http.get(f"/api/v1/tokens/{JUP}")
    assert r.status_code == 200
    b = r.json()
    assert b["indicators"]["top_pool_share"]["reason"] == "data_unavailable"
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


async def test_random_mints_capped_per_ip(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    # Pin the limiter's clock: the 50 requests must not straddle a fixed-window boundary, or
    # the counter resets mid-test and a second window's quota leaks through.
    monkeypatch.setattr("app.api.limits.time", SimpleNamespace(time=lambda: 1_800_000_030.0))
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


TOKEN_RE = rf"^{OC}/tokens/[^/?]+(\?.*)?$"
TOKEN_POOLS_RE = rf"^{OC}/tokens/[^/?]+/pools"


def pin_limiter_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep every request in one fixed rate-limit window."""
    monkeypatch.setattr("app.api.limits.time", SimpleNamespace(time=lambda: 1_800_000_030.0))


async def add_tokens(env: Env, mints: Sequence[str], tracking: TokenTracking) -> None:
    for i, m in enumerate(mints):
        env.session.add(Token(mint=m, symbol=f"T{i}", name=f"T{i}", tracking=tracking))
    await env.session.flush()


async def charged_misses(env: Env) -> int:
    keys = await env.redis.keys(f"rl:{UPSTREAM_MISS.name}:*")
    values = await env.redis.mget(keys) if keys else []
    return sum(int(v or 0) for v in values)


async def test_tracked_mints_exempt_from_per_ip_miss_cap(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    pin_limiter_clock(monkeypatch)
    core = [mint(100 + i) for i in range(15)]
    watch = [mint(200 + i) for i in range(15)]
    await add_tokens(env, core, TokenTracking.core)
    await add_tokens(env, watch, TokenTracking.watch)
    with respx.mock(assert_all_called=False) as router:
        token = router.get(url__regex=TOKEN_RE).mock(
            return_value=Response(200, json=load_fixture("onchain_token_onchain_only"))
        )
        pools = router.get(url__regex=TOKEN_POOLS_RE).mock(
            return_value=Response(200, json=load_fixture("onchain_token_pools_onchain_only"))
        )
        router.get(f"{OC}/pools/{WARREN_POOL}/ohlcv/hour").mock(
            return_value=Response(200, json=many_candles(3600, 100))
        )
        codes: list[int] = []
        for m in [*core, *watch]:
            codes.append((await env.http.get(f"/api/v1/tokens/{m}")).status_code)
            codes.append((await env.http.get(f"/api/v1/tokens/{m}/pools")).status_code)
            codes.append(
                (await env.http.get(f"/api/v1/tokens/{m}/chart", params={"days": 1})).status_code
            )
    # 30 tokens x (token + pools) plus one pool chart: far over 20 misses from one IP
    assert (token.call_count, pools.call_count) == (30, 30)
    assert token.call_count + pools.call_count > UPSTREAM_MISS.limit
    assert set(codes) == {200}
    assert await charged_misses(env) == 0
    assert upstream_miss_exempt.get() is False  # nothing leaked into the caller's context


async def test_untracked_mints_still_capped_after_tracked_requests(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    pin_limiter_clock(monkeypatch)
    tracked_mints = [mint(300 + i) for i in range(5)]
    untracked = [mint(400 + i) for i in range(UPSTREAM_MISS.limit + 5)]
    await add_tokens(env, tracked_mints, TokenTracking.core)
    await add_tokens(env, untracked, TokenTracking.none)
    with respx.mock(assert_all_called=False) as router:
        router.get(url__regex=TOKEN_POOLS_RE).mock(
            return_value=Response(200, json=load_fixture("onchain_token_pools_onchain_only"))
        )
        codes: list[int] = []
        # interleave: each untracked request directly follows an exempt one
        for i, m in enumerate(untracked):
            if i < len(tracked_mints):
                tracked_r = await env.http.get(f"/api/v1/tokens/{tracked_mints[i]}/pools")
                assert tracked_r.status_code == 200
            codes.append((await env.http.get(f"/api/v1/tokens/{m}/pools")).status_code)
    assert codes[: UPSTREAM_MISS.limit] == [200] * UPSTREAM_MISS.limit
    assert codes[UPSTREAM_MISS.limit :] == [429] * 5
    assert await charged_misses(env) == len(untracked)


async def test_exempt_flag_does_not_leak_to_next_request(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A pool page right after a tracked token page is still charged to the IP."""
    pin_limiter_clock(monkeypatch)
    await add_tokens(env, [mint(600)], TokenTracking.core)
    with respx.mock(assert_all_called=False) as router:
        router.get(url__regex=TOKEN_POOLS_RE).mock(
            return_value=Response(200, json=load_fixture("onchain_token_pools_onchain_only"))
        )
        router.get(f"{OC}/pools/{POOL}").mock(
            return_value=Response(200, json=load_fixture("onchain_pool_include"))
        )
        tracked_r = await env.http.get(f"/api/v1/tokens/{mint(600)}/pools")
        assert tracked_r.status_code == 200 and await charged_misses(env) == 0
        pool_r = await env.http.get(f"/api/v1/pools/{POOL}")
    assert pool_r.status_code == 200
    assert await charged_misses(env) == 1
    assert upstream_miss_exempt.get() is False


async def test_tracked_mints_still_bound_by_global_hourly_cap(env: Env) -> None:
    cap = 3
    http = httpx.AsyncClient()
    cg = build_client(make_settings(CG_INTERACTIVE_HOURLY_CAP=cap), env.redis, http)
    cg._sleep = _no_sleep

    async def _cg() -> CoinGeckoClient:
        return cg

    env.app.dependency_overrides[get_coingecko] = _cg
    tracked_mints = [mint(500 + i) for i in range(cap + 2)]
    await add_tokens(env, tracked_mints, TokenTracking.core)
    try:
        with respx.mock(assert_all_called=False) as router:
            pools = router.get(url__regex=TOKEN_POOLS_RE).mock(
                return_value=Response(200, json=load_fixture("onchain_token_pools_onchain_only"))
            )
            codes = [
                (await env.http.get(f"/api/v1/tokens/{m}/pools")).status_code for m in tracked_mints
            ]
    finally:
        await http.aclose()
    assert pools.call_count == cap
    assert codes == [200] * cap + [503] * 2  # refused by BudgetGuard, not the per-IP cap
    assert await charged_misses(env) == 0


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


# -- Phase 3: baselines and indicators --------------------------------------------------------


def utcnow() -> datetime:
    return datetime.now(UTC)


def recent_chart(vol: float, now: datetime) -> dict[str, Any]:
    """market_chart?days=8&interval=daily: 8 midnight points ending today 00:00 plus a live one."""
    mid = datetime(now.year, now.month, now.day, tzinfo=UTC)
    pts = [[int((mid - timedelta(days=i)).timestamp() * 1000), vol] for i in range(7, -1, -1)]
    return {"total_volumes": [*pts, [int(now.timestamp() * 1000), 123456789.0]]}


def recent_ohlcv(volumes: Sequence[float], now: datetime) -> dict[str, Any]:
    """Pool ohlcv/day: newest first, index 0 = today's partial day, then yesterday back."""
    mid = datetime(now.year, now.month, now.day, tzinfo=UTC)
    lst = [
        [int((mid - timedelta(days=i)).timestamp()), 1.0, 2.0, 0.5, 1.5, v]
        for i, v in enumerate(volumes)
    ]
    return {"data": {"attributes": {"ohlcv_list": lst}}}


async def seed_baseline(
    env: Env,
    mint_: str,
    volumes: Sequence[float],
    *,
    source: BaselineSource = BaselineSource.coingecko_aggregate,
    pool: str | None = None,
    newest: date | None = None,
) -> None:
    newest = newest or (utcnow().date() - timedelta(days=1))
    for i, v in enumerate(reversed(volumes)):
        env.session.add(
            VolumeBaseline(
                mint=mint_,
                source=source,
                day=newest - timedelta(days=i),
                volume_usd=v,
                pool_address=pool,
            )
        )
    await env.session.flush()


async def baseline_rows(env: Env, mint_: str) -> list[VolumeBaseline]:
    stmt = select(VolumeBaseline).where(VolumeBaseline.mint == mint_).order_by(VolumeBaseline.day)
    return list((await env.session.execute(stmt)).scalars())


async def add_tracked(
    env: Env, mint_: str, symbol: str, *, listed: bool, tracking: TokenTracking, rank: int = 5
) -> None:
    env.session.add(
        Token(
            mint=mint_,
            coingecko_id=f"id-{symbol.lower()}" if listed else None,
            symbol=symbol,
            name=symbol,
            tracking=tracking,
            market_cap_rank=rank,
        )
    )
    await env.session.flush()


async def seed_top_pool(env: Env, mint_: str, pool: str) -> None:
    stats = {"liquidity_usd": 1e6, "top_pool": {"address": pool, "volume_24h_usd": 5e6}}
    await tracked._write(env.redis, "core", "onchain", utcnow(), {mint_: stats})


async def run_refresh(env: Env, now: datetime) -> dict[str, int]:
    return await refresh_baselines(env.session, env.cg, env.redis, now)


async def snapshot(env: Env, *mints: str) -> list[tuple[str, str, date, float]]:
    out: list[tuple[str, str, date, float]] = []
    for m in mints:
        out += [(r.mint, r.source.value, r.day, r.volume_usd) for r in await baseline_rows(env, m)]
    return out


async def test_baseline_upsert_idempotent(env: Env) -> None:
    now = utcnow()
    await add_tracked(env, mint(1), "AAA", listed=True, tracking=TokenTracking.core)
    await add_tracked(env, mint(2), "BBB", listed=False, tracking=TokenTracking.core)
    await seed_top_pool(env, mint(2), "poolB")
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{BASE}/coins/id-aaa/market_chart").mock(
            return_value=Response(200, json=recent_chart(100.0, now))
        )
        router.get(f"{OC}/pools/poolB/ohlcv/day").mock(
            return_value=Response(200, json=recent_ohlcv([9.0, *[50.0] * 7], now))
        )
        first = await run_refresh(env, now)
        snap = await snapshot(env, mint(1), mint(2))
        second = await run_refresh(env, now)
        snap2 = await snapshot(env, mint(1), mint(2))
    assert first == second == {"listed": 1, "unlisted": 1, "skipped": 0, "failed": 0}
    assert snap == snap2 and len(snap) == 14  # 7 complete days per source, no duplicates


async def test_baseline_keeps_only_last_eight_days(env: Env) -> None:
    now = utcnow()
    await add_tracked(env, mint(1), "AAA", listed=True, tracking=TokenTracking.core)
    await seed_baseline(env, mint(1), [1.0] * 12, newest=now.date() - timedelta(days=3))
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{BASE}/coins/id-aaa/market_chart").mock(
            return_value=Response(200, json=recent_chart(100.0, now))
        )
        await run_refresh(env, now)
    days = [r.day for r in await baseline_rows(env, mint(1))]
    assert len(days) == 8 and max(days) == now.date() - timedelta(days=1)


async def test_baseline_excludes_partial_today(env: Env) -> None:
    now = utcnow()
    today = now.date()
    await add_tracked(env, mint(1), "AAA", listed=True, tracking=TokenTracking.core)
    await add_tracked(env, mint(2), "BBB", listed=False, tracking=TokenTracking.core)
    await seed_top_pool(env, mint(2), "poolB")
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{BASE}/coins/id-aaa/market_chart").mock(
            return_value=Response(200, json=recent_chart(100.0, now))
        )
        router.get(f"{OC}/pools/poolB/ohlcv/day").mock(
            return_value=Response(200, json=recent_ohlcv([777.0, *[50.0] * 7], now))
        )
        await run_refresh(env, now)
    for m in (mint(1), mint(2)):
        days = [r.day for r in await baseline_rows(env, m)]
        assert today not in days and max(days) == today - timedelta(days=1)
    assert all(r.volume_usd != 123456789.0 for r in await baseline_rows(env, mint(1)))
    assert all(r.volume_usd != 777.0 for r in await baseline_rows(env, mint(2)))


async def test_listed_and_unlisted_sources_never_mixed(env: Env) -> None:
    now = utcnow()
    await add_tracked(env, mint(1), "AAA", listed=True, tracking=TokenTracking.core)
    await add_tracked(env, mint(2), "BBB", listed=False, tracking=TokenTracking.core)
    await seed_top_pool(env, mint(2), "poolB")
    with respx.mock(assert_all_called=False) as router:
        listed_route = router.get(f"{BASE}/coins/id-aaa/market_chart").mock(
            return_value=Response(200, json=recent_chart(100.0, now))
        )
        pool_route = router.get(f"{OC}/pools/poolB/ohlcv/day").mock(
            return_value=Response(200, json=recent_ohlcv([1.0, *[50.0] * 7], now))
        )
        await run_refresh(env, now)
    assert (listed_route.call_count, pool_route.call_count) == (1, 1)
    agg = BaselineSource.coingecko_aggregate
    assert {r.source for r in await baseline_rows(env, mint(1))} == {agg}
    assert {r.source for r in await baseline_rows(env, mint(2))} == {
        BaselineSource.onchain_top_pool
    }
    assert {r.pool_address for r in await baseline_rows(env, mint(2))} == {"poolB"}


async def test_unlisted_token_ignores_aggregate_baseline(env: Env) -> None:
    """A foreign-source baseline on an unlisted token is never used for the comparison."""
    await add_tracked(env, mint(1), "AAA", listed=False, tracking=TokenTracking.core)
    await seed_top_pool(env, mint(1), "poolX")
    await seed_baseline(env, mint(1), [1.0] * 7, source=BaselineSource.coingecko_aggregate)
    body = (await env.http.get("/api/v1/tokens")).json()
    vm = body["items"][0]["indicators"]["volume_vs_median"]
    assert vm["value"] is None and vm["reason"] == "insufficient_history"
    assert vm["source"] == "onchain_top_pool"


async def test_unlisted_baseline_resets_when_top_pool_changes(env: Env) -> None:
    now = utcnow()
    await add_tracked(env, mint(2), "BBB", listed=False, tracking=TokenTracking.core)
    await seed_top_pool(env, mint(2), "poolA")
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{OC}/pools/poolA/ohlcv/day").mock(
            return_value=Response(200, json=recent_ohlcv([1.0, *[50.0] * 7], now))
        )
        router.get(f"{OC}/pools/poolB/ohlcv/day").mock(
            return_value=Response(200, json=recent_ohlcv([1.0, 70.0, 70.0, 70.0], now))
        )
        await run_refresh(env, now)
        rows = await baseline_rows(env, mint(2))
        assert len(rows) == 7 and {r.pool_address for r in rows} == {"poolA"}
        await seed_top_pool(env, mint(2), "poolB")
        await run_refresh(env, now)
    rows = await baseline_rows(env, mint(2))
    # reset: pool A's history is gone, only pool B's 3 complete days remain
    assert [(r.pool_address, r.volume_usd) for r in rows] == [("poolB", 70.0)] * 3


async def test_baseline_job_skips_failures_and_base_asset(env: Env) -> None:
    now = utcnow()
    await add_tracked(env, mint(1), "AAA", listed=True, tracking=TokenTracking.core)
    await add_tracked(env, mint(2), "BBB", listed=True, tracking=TokenTracking.core, rank=6)
    await add_tracked(env, WSOL, "SOL", listed=False, tracking=TokenTracking.core, rank=1)
    await env.session.commit()  # the job rolls back a failed token, so persist the setup first
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{BASE}/coins/id-aaa/market_chart").mock(return_value=Response(500, text="x"))
        router.get(f"{BASE}/coins/id-bbb/market_chart").mock(
            return_value=Response(200, json=recent_chart(100.0, now))
        )
        counts = await run_refresh(env, now)
        onchain_calls = [c for c in router.calls if "/onchain/" in c.request.url.path]
    assert counts == {"listed": 1, "unlisted": 0, "skipped": 1, "failed": 1}
    assert onchain_calls == []  # no on-chain path for SOL/wSOL
    assert await baseline_rows(env, mint(1)) == [] and len(await baseline_rows(env, mint(2))) == 7


async def test_sol_onchain_indicators_not_meaningful(env: Env) -> None:
    await add_tracked(env, WSOL, "SOL", listed=True, tracking=TokenTracking.core, rank=1)
    await seed_baseline(env, WSOL, [1e9] * 7)
    row = market_row("id-sol", 1)
    row["total_volume"] = 3e9
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{BASE}/coins/id-sol").mock(
            return_value=Response(200, json=load_fixture("coins_id_solana"))
        )
        router.get(f"{BASE}/coins/markets").mock(return_value=Response(200, json=[row]))
        router.get(f"{OC}/tokens/{WSOL}").mock(
            return_value=Response(200, json=load_fixture("onchain_token_sol_top_pools"))
        )
        pools = router.get(f"{OC}/tokens/{WSOL}/pools").mock(
            return_value=Response(200, json=load_fixture("onchain_token_pools_sol"))
        )
        r = await env.http.get(f"/api/v1/tokens/{WSOL}")
    assert r.status_code == 200, r.text
    ind = r.json()["indicators"]
    assert pools.call_count == 0  # polluted base-asset pools are never fetched
    for key in ("dex_volume_to_liquidity", "top_pool_share", "buy_sell_ratio"):
        assert ind[key]["value"] is None
        assert ind[key]["reason"] == "not_meaningful_for_base_asset"
    vm = ind["volume_vs_median"]  # still computed, from the CoinGecko aggregate
    assert vm["source"] == "coingecko_aggregate" and vm["value"] == pytest.approx(2.0)


async def test_token_indicators_present_with_reasons(env: Env) -> None:
    """On-chain-only, untracked: on-demand baseline from the pinned pool, never the aggregate."""
    now = utcnow()
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{OC}/tokens/{WARREN}").mock(
            return_value=Response(200, json=load_fixture("onchain_token_onchain_only"))
        )
        router.get(f"{OC}/tokens/{WARREN}/pools").mock(
            return_value=Response(200, json=load_fixture("onchain_token_pools_onchain_only"))
        )
        router.get(f"{OC}/pools/{WARREN_POOL}/ohlcv/day").mock(
            return_value=Response(200, json=recent_ohlcv([5.0, *[1_000_000.0] * 7], now))
        )
        r = await env.http.get(f"/api/v1/tokens/{WARREN}")
    assert r.status_code == 200, r.text
    ind = r.json()["indicators"]
    assert set(ind) == {
        "volume_vs_median",
        "dex_volume_to_liquidity",
        "top_pool_share",
        "buy_sell_ratio",
    }
    vm = ind["volume_vs_median"]
    assert vm["source"] == "onchain_top_pool"
    assert vm["value"] == pytest.approx(8_077_329.99053711 / 1_000_000.0 - 1)  # the pinned pool's
    dex = ind["dex_volume_to_liquidity"]
    assert dex["value"] == pytest.approx(11_649_743.52 / 81_148.27, rel=1e-3)
    assert dex["source"] == "onchain"
    assert 0 < ind["top_pool_share"]["value"] < 1
    assert ind["buy_sell_ratio"]["value"] == pytest.approx(
        (67157 + 8076 + 6426 + 3006 + 3152) / (48864 + 5908 + 5115 + 2635 + 2913)
    )


async def test_token_indicators_reasons_for_missing_inputs(env: Env) -> None:
    now = utcnow()
    one_pool = load_fixture("onchain_token_pools_onchain_only")
    one_pool["data"] = one_pool["data"][:1]
    one_pool["data"][0]["attributes"]["transactions"]["h24"]["sells"] = 0
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{OC}/tokens/{WARREN}").mock(
            return_value=Response(200, json=load_fixture("onchain_token_onchain_only"))
        )
        router.get(f"{OC}/tokens/{WARREN}/pools").mock(return_value=Response(200, json=one_pool))
        router.get(f"{OC}/pools/{WARREN_POOL}/ohlcv/day").mock(
            return_value=Response(200, json=recent_ohlcv([5.0, 1.0, 2.0], now))
        )
        r = await env.http.get(f"/api/v1/tokens/{WARREN}")
    ind = r.json()["indicators"]
    assert ind["volume_vs_median"]["reason"] == "insufficient_history"  # 2 complete days
    assert ind["volume_vs_median"]["value"] is None
    assert ind["top_pool_share"]["value"] == 1.0
    assert ind["buy_sell_ratio"]["reason"] == "no_sells"
    assert ind["dex_volume_to_liquidity"]["value"] is not None


async def test_tracked_token_reads_stored_baseline_and_flags_pool_change(env: Env) -> None:
    await add_tracked(env, WARREN, "WARREN", listed=False, tracking=TokenTracking.watch)
    await seed_baseline(
        env, WARREN, [1_000_000.0] * 7, source=BaselineSource.onchain_top_pool, pool="oldPool"
    )
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{OC}/tokens/{WARREN}").mock(
            return_value=Response(200, json=load_fixture("onchain_token_onchain_only"))
        )
        router.get(f"{OC}/tokens/{WARREN}/pools").mock(
            return_value=Response(200, json=load_fixture("onchain_token_pools_onchain_only"))
        )
        ohlcv = router.get(f"{OC}/pools/{WARREN_POOL}/ohlcv/day")
        r = await env.http.get(f"/api/v1/tokens/{WARREN}")
    vm = r.json()["indicators"]["volume_vs_median"]
    assert (vm["value"], vm["reason"]) == (None, "top_pool_changed")
    assert ohlcv.call_count == 0  # tracked tokens never fetch baselines on demand


async def seed_unusual(env: Env) -> None:
    specs = [
        Spec(WSOL, "SOL", 1, vol=5e9),  # median 5e9: ratio 0
        Spec(mint(1), "AAA", 2, vol=3e6),  # median 1e6: +2.0 -> flagged
        Spec(mint(2), "BBB", 3, vol=2e6),  # median 1e6: +1.0 -> flagged (boundary)
        Spec(mint(3), "CCC", 4, vol=None),  # no volume
        Spec(mint(4), "DDD", 5, vol=50_000.0),  # +4.0 but under the $100k floor
        Spec(mint(5), "EEE", 6, vol=1.5e6),  # +0.5
        Spec(mint(6), "FFF", 7, vol=9e6),  # no baseline at all
        Spec(mint(7), "GGG", 8, vol=9e6),  # +8.0: biggest
    ]
    await seed_core(env, specs)
    baselines = {
        WSOL: 5e9,
        mint(1): 1e6,
        mint(2): 1e6,
        mint(3): 1e6,
        mint(4): 10_000.0,
        mint(5): 1e6,
        mint(7): 1e6,
    }
    for m, v in baselines.items():
        await seed_baseline(env, m, [v] * 7)


async def test_overview_unusual_volume_flagged_only(env: Env) -> None:
    await seed_unusual(env)
    with respx.mock(assert_all_called=False) as router:
        mock_trending(router)
        body = (await env.http.get("/api/v1/overview")).json()
    section = body["unusual_volume"]
    assert [t["symbol"] for t in section["data"]] == ["GGG", "AAA", "BBB"]  # value descending
    assert section["data"][0]["indicators"]["volume_vs_median"]["value"] == pytest.approx(8.0)
    assert section["reason"] is None and section["as_of"] is not None


async def test_overview_unusual_volume_capped_at_ten(env: Env) -> None:
    specs = [Spec(mint(i), f"T{i:02d}", i + 1, vol=5e6) for i in range(1, 13)]
    await seed_core(env, specs)
    for i, s in enumerate(specs):
        await seed_baseline(env, s.mint, [5e6 / (2 + i)] * 7)  # strictly decreasing multiples
    with respx.mock(assert_all_called=False) as router:
        mock_trending(router)
        body = (await env.http.get("/api/v1/overview")).json()
    got = [t["symbol"] for t in body["unusual_volume"]["data"]]
    assert got == [f"T{i:02d}" for i in range(12, 2, -1)]  # top 10, biggest multiple first


async def test_discovery_sort_by_volume_vs_median(env: Env) -> None:
    await seed_unusual(env)
    desc = (await env.http.get("/api/v1/tokens", params={"sort": "volume_vs_median"})).json()
    syms = [t["symbol"] for t in desc["items"]]
    assert syms[:6] == ["GGG", "DDD", "AAA", "BBB", "EEE", "SOL"]
    assert syms[6:] == ["CCC", "FFF"]  # nulls last, in rank order
    asc = (
        await env.http.get("/api/v1/tokens", params={"sort": "volume_vs_median", "order": "asc"})
    ).json()
    assert [t["symbol"] for t in asc["items"]] == [
        "SOL", "EEE", "BBB", "AAA", "DDD", "GGG", "CCC", "FFF",
    ]  # fmt: skip
    assert set(desc["items"][0]["indicators"]) == {"volume_vs_median", "dex_volume_to_liquidity"}


async def test_discovery_sort_by_dex_vol_liq(env: Env) -> None:
    specs = [
        Spec(mint(1), "AAA", 1, liq=100.0),  # 5/100
        Spec(mint(2), "BBB", 2, liq=10.0),  # 5/10
        Spec(mint(3), "CCC", 3, liq=None),  # no on-chain row
    ]
    await seed_core(env, specs)
    body = (await env.http.get("/api/v1/tokens", params={"sort": "dex_vol_liq"})).json()
    assert [t["symbol"] for t in body["items"]] == ["BBB", "AAA", "CCC"]
    assert body["items"][0]["indicators"]["dex_volume_to_liquidity"]["value"] == pytest.approx(0.5)


# -- insights ----------------------------------------------------------------------------------


async def seed_with_stablecoin(env: Env) -> None:
    await seed_core(env, [*seed_specs(), Spec(mint(7), "USDC", 8, change=0.01)])
    usdc = await env.session.get(Token, mint(7))
    assert usdc is not None
    usdc.is_stablecoin, usdc.is_yield_stable = True, False
    await env.session.flush()


async def test_overview_insights_stablecoin_param(env: Env) -> None:
    await seed_with_stablecoin(env)
    with respx.mock(assert_all_called=False) as router:
        mock_trending(router)
        ex = (await env.http.get("/api/v1/overview")).json()
        inc = (await env.http.get("/api/v1/overview", params={"stablecoins": "include"})).json()
        bad = await env.http.get("/api/v1/overview", params={"stablecoins": "maybe"})
        rows = (await env.http.get("/api/v1/tokens")).json()["items"]
    assert bad.status_code == 422
    e, i = ex["insights"]["data"], inc["insights"]["data"]
    assert ex["insights"]["reason"] is None and ex["insights"]["as_of"] is not None
    assert e["population"]["stablecoins"] == "exclude"
    assert (
        e["population"]["stablecoins_excluded"] == 1
        and i["population"]["stablecoins_excluded"] == 0
    )
    # CCC has no volume and FFF no 24h change: both are left out of the one shared population.
    assert e["population"]["label"] == (
        "4 tracked tokens besides SOL, 1 stable-value token excluded; "
        "2 more without a 24h change or volume left out"
    )
    assert (e["population"]["movers"], i["population"]["movers"]) == (4, 5)
    assert e["headline"]["text"] == "SOL is up 2.0% today, and 3 of 4 tracked tokens rose with it."
    assert i["headline"]["text"] == "SOL is up 2.0% today, and 3 of 5 tracked tokens rose with it."
    for body, data in ((ex, e), (inc, i)):
        n = data["population"]["movers"]
        assert data["glance"]["breadth"]["n"] == n and data["sol_relative"]["n"] == n
        # one snapshot: SOL's change is the same everywhere
        sol_change = body["sol"]["data"]["market"]["change_24h_pct"]
        assert data["sol_relative"]["sol_change_24h_pct"] == sol_change == 2.0
        assert data["glance"]["breadth"]["sol_change_24h_pct"] == sol_change
    assert [g["label"] for g in e["sol_relative"]["groups"]] == [
        "Lagged SOL",
        "Moved with SOL",
        "Rose more than SOL",
    ]
    assert len(e["pools"]["rows"]) == 5 and e["pools"]["answer"]["text"]
    assert {c["id"] for c in e["cards"]} >= {"biggest_gain", "change_24h", "trending_volume"}
    assert "sol_price" not in {c["id"] for c in e["cards"]}  # the seeded SOL has no 7d change
    flags = {r["symbol"]: r["is_stablecoin"] for r in rows}
    assert flags["USDC"] is True and flags["AAA"] is None


async def test_overview_insights_unavailable_when_rows_too_old(env: Env) -> None:
    old = datetime.now(UTC) - timedelta(hours=1)
    await seed_core(env, seed_specs(), built_at=old)
    with respx.mock(assert_all_called=False) as router:
        mock_trending(router)
        body = (await env.http.get("/api/v1/overview")).json()
    assert body["insights"]["data"] is None
    assert body["insights"]["reason"] == "data_unavailable"


def mock_jup_detail(router: respx.MockRouter, coin_id: str) -> None:
    router.get(f"{BASE}/coins/{coin_id}").mock(
        return_value=Response(200, json=load_fixture("coins_id_jupiter"))
    )
    router.get(f"{OC}/tokens/{JUP}").mock(
        return_value=Response(200, json=load_fixture("onchain_token_jup"))
    )
    router.get(f"{OC}/tokens/{JUP}/pools").mock(
        return_value=Response(200, json=load_fixture("onchain_token_pools_sol"))
    )


async def test_token_read_and_context_for_tracked_token(env: Env) -> None:
    await seed_core(
        env,
        [
            Spec(WSOL, "SOL", 1, change=-8.4, mcap=9e10),
            Spec(JUP, "JUP", 2, change=-9.6, mcap=1e9),
            Spec(mint(1), "AAA", 3, change=-12.0, mcap=5e8),
            Spec(mint(2), "USDC", 4, change=0.0, mcap=9e11),
        ],
    )
    usdc = await env.session.get(Token, mint(2))
    assert usdc is not None
    usdc.is_stablecoin = True
    await env.session.flush()
    with respx.mock(assert_all_called=False) as router:
        mock_jup_detail(router, "id-jup")
        r = await env.http.get(f"/api/v1/tokens/{JUP}")
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["read"][0] == {
        "kind": "fact",
        "text": "JUP is down 9.6% today: 1.2 points behind SOL today (\u22128.4%).",
        "refs": ["change_24h_pct", "sol_change_24h_pct"],
        "evidence": [],
    }
    assert all(s["kind"] in {"fact", "analysis"} for s in b["read"])
    ctx = b["context"]
    assert ctx["tracked"] is True and ctx["population"] == 3  # USDC excluded
    assert ctx["change_24h"] == {
        "text": "Fell more than 1 of 2 other tracked tokens",
        "rank": 2,
        "of": 3,
    }
    assert ctx["market_cap"]["text"] == "2nd largest of 3 tracked tokens"
    assert ctx["sol_change_24h_pct"] == -8.4


async def test_token_read_untracked_and_onchain_only(env: Env, jup_token: Token) -> None:
    env.session.add(jup_token)
    await env.session.flush()
    row = market_row(JUP_ID, 80)
    with respx.mock(assert_all_called=False) as router:
        mock_jup_detail(router, JUP_ID)
        router.get(f"{BASE}/coins/markets").mock(return_value=Response(200, json=[row]))
        router.get(f"{BASE}/coins/{JUP_ID}/market_chart").mock(
            return_value=Response(
                200, json=load_fixture("market_chart_jupiter-exchange-solana_8d_daily")
            )
        )
        listed = (await env.http.get(f"/api/v1/tokens/{JUP}")).json()
        router.get(f"{OC}/tokens/{WARREN}").mock(
            return_value=Response(200, json=load_fixture("onchain_token_onchain_only"))
        )
        router.get(f"{OC}/tokens/{WARREN}/pools").mock(
            return_value=Response(200, json=load_fixture("onchain_token_pools_onchain_only"))
        )
        router.get(f"{OC}/pools/{WARREN_POOL}/ohlcv/day").mock(
            return_value=Response(200, json=many_candles(86400, 30))
        )
        warren = await env.http.get(f"/api/v1/tokens/{WARREN}")
    # no tracked snapshot: no SOL comparison and no rank lines, but no error either
    assert listed["read"][0]["text"] == "JUP is up 1.5% today and down 2.0% over 7 days."
    assert listed["context"]["tracked"] is False
    assert listed["context"]["change_24h"] is None and listed["context"]["market_cap"] is None
    assert warren.status_code == 200, warren.text
    w = warren.json()
    assert all(s["kind"] == "analysis" for s in w["read"])  # no market data: no price fact
    assert w["context"]["tracked"] is False and w["context"]["dex_volume_share"] is None
