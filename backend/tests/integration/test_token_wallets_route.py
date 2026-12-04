import os
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import fakeredis
import pytest
import respx
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.coingecko import CoinGeckoClient, get_coingecko
from app.db import get_session
from app.main import create_app
from app.models import Token, TokenTracking
from app.models import TradeEvent as TradeEventRow
from app.models.observation import Observation
from app.redis import get_redis
from tests.conftest import load_fixture
from tests.support import BASE, WSOL, make_client

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]

MINT = "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3"
OC = f"{BASE}/onchain/networks/solana"


@dataclass
class Env:
    http: AsyncClient
    session: AsyncSession
    redis: fakeredis.FakeAsyncRedis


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
    session.add(Token(mint=MINT, symbol="LONG", name="Longtail", tracking=TokenTracking.none))
    session.add(Token(mint=WSOL, symbol="SOL", name="Solana", tracking=TokenTracking.none))
    await session.flush()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield Env(c, session, redis)
    await http.aclose()


def mock_all(router: respx.MockRouter, mint: str = MINT, traders: Response | None = None) -> None:
    router.get(f"{OC}/tokens/{mint}/trades").mock(
        return_value=Response(200, json=load_fixture("onchain_token_trades_longtail"))
    )
    router.get(f"{OC}/tokens/{mint}/top_traders").mock(
        return_value=traders
        or Response(200, json=load_fixture("onchain_token_top_traders_longtail"))
    )
    router.get(f"{OC}/tokens/{mint}/top_holders").mock(
        return_value=Response(200, json=load_fixture("onchain_token_top_holders_longtail"))
    )


async def count(env: Env, model: Any, *where: Any) -> int:
    return await env.session.scalar(select(func.count()).select_from(model).where(*where)) or 0


async def test_token_wallets_shape_and_persistence(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        mock_all(router)
        r = await env.http.get(f"/api/v1/tokens/{MINT}/wallets")
        assert r.status_code == 200
        body = r.json()
        assert set(body) == {
            "activity",
            "top_traders",
            "holders",
            "read",
            "unavailable",
            "as_of",
            "stale",
        }
        assert body["unavailable"] == {}
        assert body["activity"]["distinct_wallets"] > 0
        assert len(body["top_traders"]) == 10  # the recording holds ten
        row = body["top_traders"][0]
        assert row["explorer_url"] == f"https://solscan.io/account/{row['address']}"
        assert body["holders"]["top10_pct"] > 0
        assert 1 <= len(body["read"]) <= 3
        stored = await count(env, TradeEventRow, TradeEventRow.mint == MINT)
        assert stored > 0
        obs = await count(env, Observation, Observation.kind == "token.wallet_concentration")
        assert obs == 1
        evidence = (await env.session.scalars(select(Observation))).one()
        assert evidence.subject_id == MINT
        assert evidence.evidence["wallets"] and evidence.evidence["wallets"][0]["tx_hashes"]
        # A second request is served from cache: no duplicate trades, no second observation.
        await env.http.get(f"/api/v1/tokens/{MINT}/wallets")
        assert await count(env, TradeEventRow, TradeEventRow.mint == MINT) == stored
        assert await count(env, Observation, Observation.kind == "token.wallet_concentration") == 1


@pytest.mark.parametrize("status", [400, 404, 422])
async def test_token_wallets_unsupported_token_returns_reason(env: Env, status: int) -> None:
    with respx.mock(assert_all_called=False) as router:
        mock_all(router, traders=Response(status, json={"error": "nope"}))
        r = await env.http.get(f"/api/v1/tokens/{MINT}/wallets")
    assert r.status_code == 200
    body = r.json()
    assert body["unavailable"] == {"top_traders": "not_supported_for_token"}
    assert body["top_traders"] == []
    assert body["activity"] is not None and body["holders"] is not None


async def test_token_wallets_sol_top_traders_404(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        mock_all(router, mint=WSOL, traders=Response(404, json={"error": "Not found"}))
        r = await env.http.get(f"/api/v1/tokens/{WSOL}/wallets")
    assert r.status_code == 200
    assert r.json()["unavailable"]["top_traders"] == "not_supported_for_token"


async def test_token_wallets_parts_degrade_independently(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{OC}/tokens/{MINT}/trades").mock(return_value=Response(500, text="boom"))
        router.get(f"{OC}/tokens/{MINT}/top_traders").mock(return_value=Response(500, text="boom"))
        router.get(f"{OC}/tokens/{MINT}/top_holders").mock(
            return_value=Response(200, json=load_fixture("onchain_token_top_holders_longtail"))
        )
        r = await env.http.get(f"/api/v1/tokens/{MINT}/wallets")
    assert r.status_code == 200
    body = r.json()
    assert body["unavailable"] == {
        "activity": "data_unavailable",
        "top_traders": "data_unavailable",
    }
    assert body["activity"] is None and body["holders"] is not None
    assert [s["text"] for s in body["read"]] == [
        s["text"] for s in body["read"] if "holders own" in s["text"]
    ]


async def test_token_wallets_invalid_mint_is_422(env: Env) -> None:
    assert (await env.http.get("/api/v1/tokens/notamint/wallets")).status_code == 422
