import copy
import json
import os
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import fakeredis
import httpx
import pytest
import respx
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession
from structlog.testing import capture_logs

from app.coingecko import CoinGeckoClient, get_coingecko
from app.config import Settings
from app.db import get_session
from app.jupiter import ORDER_PATH, JupiterClient, build_jupiter_client, get_jupiter
from app.main import create_app
from app.models import Token, TokenTracking
from app.redis import get_redis
from app.reports.narrative import advice_words
from app.services.depth import _sig3
from tests.conftest import load_fixture
from tests.support import BASE, WSOL, make_client

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]

WARREN = "F48FcVZSX7yj17mN8ig4GQKY6gM4QK3gzRgxTrTegam4"  # top pool is raydium (constant product)
LONG = "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3"  # only CLMM / orca / meteora pools
OC = f"{BASE}/onchain/networks/solana"
JUP_BASE = "https://api.jup.ag"
JUP_KEY = "jup-route-secret-key-789"
FIXTURES = Path(__file__).parent.parent / "fixtures"


def jup_fixture(name: str) -> Any:
    return json.loads((FIXTURES / "jupiter" / f"{name}.json").read_text(encoding="utf-8"))


@dataclass
class Env:
    http: AsyncClient
    session: AsyncSession
    redis: fakeredis.FakeAsyncRedis
    jup: JupiterClient
    now: list[datetime]


async def _no_sleep(_: float) -> None:
    return None


async def make_env(session: AsyncSession, key: str | None = JUP_KEY) -> AsyncIterator[Env]:
    cg, redis, _settings, http = make_client()
    cg._sleep = _no_sleep
    settings = Settings(_env_file=None, COINGECKO_API_KEY="cg", JUPITER_API_KEY=key)
    jup = build_jupiter_client(settings, redis, httpx.AsyncClient())
    jup._sleep = _no_sleep
    now = [datetime(2026, 12, 4, 10, 0, 0, tzinfo=UTC)]
    jup._clock = lambda: now[0]
    app = create_app()

    async def _session() -> AsyncIterator[AsyncSession]:
        yield session

    async def _redis() -> Any:
        return redis

    async def _cg() -> CoinGeckoClient:
        return cg

    async def _jup() -> JupiterClient:
        return jup

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[get_redis] = _redis
    app.dependency_overrides[get_coingecko] = _cg
    app.dependency_overrides[get_jupiter] = _jup
    for mint, sym in ((WARREN, "WAR"), (LONG, "LONG"), (WSOL, "SOL")):
        session.add(Token(mint=mint, symbol=sym, name=sym, tracking=TokenTracking.none))
    await session.flush()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield Env(c, session, redis, jup, now)
    await http.aclose()


@pytest.fixture
async def env(session: AsyncSession) -> AsyncIterator[Env]:
    async for e in make_env(session):
        yield e


@pytest.fixture
async def env_nokey(session: AsyncSession) -> AsyncIterator[Env]:
    async for e in make_env(session, None):
        yield e


def mock_cg(
    router: respx.MockRouter,
    mint: str = WARREN,
    token: str = "onchain_token_onchain_only",
    pools: Any = "onchain_token_pools_onchain_only",
    composition: str = "onchain_pool_composition_raydium",
) -> None:
    router.get(f"{OC}/tokens/{mint}").mock(return_value=Response(200, json=load_fixture(token)))
    doc = load_fixture(pools) if isinstance(pools, str) else pools
    router.get(f"{OC}/tokens/{mint}/pools").mock(return_value=Response(200, json=doc))
    router.get(url__regex=rf"{OC}/pools/[^/]+$").mock(
        return_value=Response(200, json=load_fixture(composition))
    )


def mock_jup(router: respx.MockRouter, **kw: Any) -> respx.Route:
    kw.setdefault("return_value", Response(200, json=jup_fixture("quote_v2_order_jup")))
    return router.get(f"{JUP_BASE}{ORDER_PATH}").mock(**kw)


async def test_depth_shape_and_values(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router, capture_logs() as events:
        mock_cg(router)
        jroute = mock_jup(router)
        r = await env.http.get(f"/api/v1/tokens/{WARREN}/depth")
        assert r.status_code == 200
        body = r.json()
        assert set(body) == {
            "sizes_usd",
            "quote_asset",
            "rows",
            "pool",
            "read",
            "quoted_at",
            "as_of",
            "stale",
        }
        assert body["sizes_usd"] == [100, 1000, 10000, 50000]
        assert body["quote_asset"] == "USDC"
        assert body["pool"] == {
            "address": "3xwCGDWimy9xYBiWBbjwfhsSMsVbVdGMFeapBBbve391",
            "dex": "raydium",
            "model": "constant_product",
            "fee": 0.0025,
            "fee_source": "documented_default",
        }
        rows = body["rows"]
        assert [x["size_usd"] for x in rows] == [100, 1000, 10000, 50000]
        impacts = [x["amm"]["cost_pct"] for x in rows]
        assert all(x["amm"]["status"] == "ok" for x in rows)
        assert impacts == sorted(impacts) and 0 < impacts[0] < impacts[-1] < 100
        for x in rows:
            assert x["route"]["status"] == "ok"
            assert x["route"]["hops"] == 1
            # One fixed fixture answers every size, so only the shared basis is checked here
            # (values: test_depth_output_and_cost_describe_the_same_sale).
            out, cost = x["route"]["output_usd"], x["route"]["cost_pct"]
            assert out == pytest.approx(x["size_usd"] * (1 - cost / 100), rel=1e-6)
            assert x["route"]["quoted_at"] is not None
            assert x["difference_pts"] is not None
            assert x["difference_pts"] == pytest.approx(
                x["route"]["cost_pct"] - x["amm"]["cost_pct"]
            )
        assert body["quoted_at"] is not None
        assert 1 <= len(body["read"]) <= 2
        assert advice_words(s["text"] for s in body["read"]) == []
        # Quote only: the one path, no taker, key only in the header, never in logs.
        assert jroute.call_count == 4
        for call in jroute.calls:
            assert call.request.url.path == "/swap/v2/order"
            assert "taker" not in call.request.url.params
            assert call.request.headers["x-api-key"] == JUP_KEY
        assert JUP_KEY not in json.dumps(events, default=str)
        assert JUP_KEY not in r.text


async def test_depth_custom_size_and_validation(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        mock_cg(router)
        mock_jup(router)
        r = await env.http.get(f"/api/v1/tokens/{WARREN}/depth?usd=2500")
        assert r.status_code == 200
        assert r.json()["sizes_usd"] == [100, 1000, 2500, 10000, 50000]
        assert (await env.http.get(f"/api/v1/tokens/{WARREN}/depth?usd=9")).status_code == 422
        assert (await env.http.get(f"/api/v1/tokens/{WARREN}/depth?usd=1000001")).status_code == 422
        assert (await env.http.get(f"/api/v1/tokens/{WARREN}/depth?usd=10")).status_code == 200
        assert (await env.http.get(f"/api/v1/tokens/{WARREN}/depth?usd=1000000")).status_code == 200


async def test_depth_statuses_never_fabricate_numbers(env: Env) -> None:
    # A CLMM-only token: the model is unsupported, and a Jupiter 400 for the $1,000 row only
    # is no_route while the other rows keep their quotes.
    def answer(request: httpx.Request) -> Response:
        if int(request.url.params["amount"]) // 1 == _raw_for(1000):
            return Response(400, json={"error": "no route"})
        return Response(200, json=jup_fixture("quote_v2_order_longtail"))

    def _raw_for(usd: int) -> int:
        return _sig3(Decimal(usd) / Decimal("0.0456306832") * Decimal(10) ** 6)

    with respx.mock(assert_all_called=False) as router:
        mock_cg(
            router,
            LONG,
            "onchain_token_longtail",
            "onchain_token_pools_longtail",
            "onchain_pool_composition_longtail",
        )
        mock_jup(router, side_effect=answer)
        r = await env.http.get(f"/api/v1/tokens/{LONG}/depth")
    assert r.status_code == 200
    body = r.json()
    assert body["pool"]["model"] == "unsupported"
    by = {x["size_usd"]: x for x in body["rows"]}
    for x in body["rows"]:
        assert x["amm"] == {
            "status": "unsupported_pool_model",
            "output_usd": None,
            "cost_pct": None,
        }
        assert x["difference_pts"] is None
    assert by[1000]["route"]["status"] == "no_route"
    for k in ("output_usd", "cost_pct", "hops", "quoted_at"):
        assert by[1000]["route"][k] is None
    for size in (100, 10000, 50000):
        assert by[size]["route"]["status"] == "ok"
    assert body["quoted_at"] is not None


async def test_depth_without_jupiter_key_makes_no_call(env_nokey: Env) -> None:
    # No key: no call at all, every route unavailable, the model is still served.
    with respx.mock(assert_all_called=False) as router:
        mock_cg(router)
        jroute = mock_jup(router)
        r2 = await env_nokey.http.get(f"/api/v1/tokens/{WARREN}/depth")
    assert r2.status_code == 200
    assert jroute.call_count == 0
    for x in r2.json()["rows"]:
        assert x["route"] == {
            "status": "unavailable",
            "output_usd": None,
            "cost_pct": None,
            "hops": None,
            "quoted_at": None,
        }
        assert x["amm"]["status"] == "ok" and x["difference_pts"] is None
    assert r2.json()["quoted_at"] is None


async def test_depth_pool_without_reserves_and_jupiter_outage(env: Env) -> None:
    comp = load_fixture("onchain_pool_composition_raydium")
    comp["data"]["attributes"]["base_token_balance"] = "0"
    with respx.mock(assert_all_called=False) as router:
        mock_cg(router)
        router.get(url__regex=rf"{OC}/pools/[^/]+$").mock(return_value=Response(200, json=comp))
        mock_jup(router, return_value=Response(500))
        r = await env.http.get(f"/api/v1/tokens/{WARREN}/depth")
    assert r.status_code == 200
    for x in r.json()["rows"]:
        assert x["amm"] == {"status": "no_reserves", "output_usd": None, "cost_pct": None}
        assert x["route"]["status"] == "unavailable" and x["route"]["output_usd"] is None


async def test_depth_failed_pools_fetch_is_not_reported_as_unsupported(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        mock_cg(router)
        router.get(f"{OC}/tokens/{WARREN}/pools").mock(return_value=Response(500))
        mock_jup(router)
        r = await env.http.get(f"/api/v1/tokens/{WARREN}/depth")
    assert r.status_code == 200
    for x in r.json()["rows"]:
        assert x["amm"] == {"status": "no_reserves", "output_usd": None, "cost_pct": None}
        assert x["route"]["status"] == "ok"


async def test_depth_non_json_jupiter_2xx_is_unavailable_not_500(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        mock_cg(router)
        mock_jup(router, return_value=Response(200, text="<html>bad gateway</html>"))
        r = await env.http.get(f"/api/v1/tokens/{WARREN}/depth")
    assert r.status_code == 200
    for x in r.json()["rows"]:
        assert x["route"]["status"] == "unavailable" and x["route"]["output_usd"] is None
        assert x["amm"]["status"] == "ok"


async def test_depth_picks_largest_constant_product_pool_not_the_top_pool(env: Env) -> None:
    doc = load_fixture("onchain_token_pools_onchain_only")
    # Put a bigger CLMM pool on top; the raydium pool must still be the one modelled.
    top = copy.deepcopy(doc["data"][0])
    top["id"] = "solana_ClmmPool1111111111111111111111111111111111"
    top["attributes"]["address"] = "ClmmPool1111111111111111111111111111111111"
    top["attributes"]["reserve_in_usd"] = "99999999"
    top["relationships"]["dex"]["data"]["id"] = "raydium-clmm"
    doc["data"].insert(0, top)
    with respx.mock(assert_all_called=False) as router:
        mock_cg(router, pools=doc)
        mock_jup(router)
        r = await env.http.get(f"/api/v1/tokens/{WARREN}/depth")
    body = r.json()
    assert body["pool"]["dex"] == "raydium" and body["pool"]["model"] == "constant_product"
    assert body["pool"]["address"] == "3xwCGDWimy9xYBiWBbjwfhsSMsVbVdGMFeapBBbve391"
    assert all(x["amm"]["status"] == "ok" for x in body["rows"])


async def test_depth_reads_pool_fee_when_present(env: Env) -> None:
    comp = load_fixture("onchain_pool_composition_raydium")
    comp["data"]["attributes"]["pool_fee_percentage"] = "0.3"
    with respx.mock(assert_all_called=False) as router:
        mock_cg(router, composition="onchain_pool_composition_raydium")
        router.get(url__regex=rf"{OC}/pools/[^/]+$").mock(return_value=Response(200, json=comp))
        mock_jup(router)
        r = await env.http.get(f"/api/v1/tokens/{WARREN}/depth")
    assert r.json()["pool"]["fee"] == pytest.approx(0.003)
    assert r.json()["pool"]["fee_source"] == "pool"


async def test_depth_output_and_cost_describe_the_same_sale(env: Env) -> None:
    """For every row with numbers, output = size x (1 - cost): both are measured against the
    token's CoinGecko price before the sale. (Before, the model's cost used the pool's own spot
    price and Jupiter's used its own USD value of a rounded amount, so "$1K returns $994"
    could sit beside "0.3% cost".)"""
    price = Decimal("0.05934966177")  # onchain_token_onchain_only price_usd, decimals 6

    def answer(request: httpx.Request) -> Response:
        raw = int(request.url.params["amount"])
        in_usd = Decimal(raw) / Decimal(10**6) * price
        doc = copy.deepcopy(jup_fixture("quote_v2_order_jup"))
        # Jupiter returns 99% of the input's CoinGecko value, but values the input its own way.
        doc["outAmount"] = str(int(in_usd * Decimal("0.99") * Decimal(10**6)))
        doc["inUsdValue"] = float(in_usd * Decimal("1.004"))
        doc["outUsdValue"] = float(in_usd * Decimal("0.99"))
        return Response(200, json=doc)

    with respx.mock(assert_all_called=False) as router:
        mock_cg(router)
        mock_jup(router, side_effect=answer)
        body = (await env.http.get(f"/api/v1/tokens/{WARREN}/depth")).json()
    for x in body["rows"]:
        size = x["size_usd"]
        for part in ("amm", "route"):
            out, cost = x[part]["output_usd"], x[part]["cost_pct"]
            assert out is not None and cost is not None, (part, size)
            assert out == pytest.approx(size * (1 - cost / 100), rel=1e-6), (part, size)
        # Jupiter's quote, on CoinGecko's price, is a 1% shortfall at every size.
        assert x["route"]["cost_pct"] == pytest.approx(1.0, abs=1e-3)
        assert x["route"]["output_usd"] == pytest.approx(size * 0.99, rel=1e-6)
        assert x["difference_pts"] == pytest.approx(x["route"]["cost_pct"] - x["amm"]["cost_pct"])


async def test_depth_serves_stale_quote_with_original_time(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        mock_cg(router)
        mock_jup(router)
        first = (await env.http.get(f"/api/v1/tokens/{WARREN}/depth")).json()
        env.now[0] = datetime(2026, 12, 4, 10, 3, 0, tzinfo=UTC)  # 3 min: past fresh, within max
        router.get(f"{JUP_BASE}{ORDER_PATH}").mock(return_value=Response(500))
        second = (await env.http.get(f"/api/v1/tokens/{WARREN}/depth")).json()
    assert second["stale"] is True
    for a, b in zip(first["rows"], second["rows"], strict=True):
        assert b["route"]["status"] == "stale"
        assert b["route"]["output_usd"] == a["route"]["output_usd"]
        assert b["route"]["quoted_at"] == a["route"]["quoted_at"]
    assert second["quoted_at"] == first["quoted_at"]


async def test_depth_for_sol_never_500s(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{OC}/tokens/{WSOL}").mock(
            return_value=Response(200, json=load_fixture("onchain_token_sol_top_pools"))
        )
        mock_jup(router)
        r = await env.http.get(f"/api/v1/tokens/{WSOL}/depth")
    assert r.status_code == 200
    body = r.json()
    assert body["pool"] is None
    assert all(x["amm"]["status"] == "unsupported_pool_model" for x in body["rows"])
    assert all(x["route"]["status"] == "ok" for x in body["rows"])


async def test_depth_unknown_token_is_404(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get(url__regex=rf"{OC}/tokens/.*").mock(return_value=Response(404, json={}))
        r = await env.http.get("/api/v1/tokens/DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263/depth")
    assert r.status_code == 404
