"""Watchlist API: auth, idempotency, the 50 cap, and rows for mints outside the tracked sets."""

import os
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import fakeredis
import pytest
import respx
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.sessions import create_session
from app.coingecko import CoinGeckoClient, get_coingecko
from app.config import get_settings
from app.db import get_session
from app.main import create_app
from app.models import Token, TokenTracking, User, WatchlistItem
from app.redis import get_redis
from tests.support import BASE, make_client, market_row, mint

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]

OC = f"{BASE}/onchain/networks/solana"
ADDRESS = "AKnL4NNf3DGWZJS6cPknBuEGnVsV4A4m5tgebLHaRSZ9"


@dataclass
class Env:
    app: FastAPI
    http: AsyncClient
    redis: fakeredis.FakeAsyncRedis
    session: AsyncSession
    cg: CoinGeckoClient
    user_id: int


async def _no_sleep(_: float) -> None:
    return None


@pytest.fixture
async def env(session: AsyncSession) -> AsyncIterator[Env]:
    cg, redis, _settings, upstream = make_client()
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
    user = User()
    session.add(user)
    await session.flush()
    sid = await create_session(redis, user_id=user.id, address=ADDRESS, ttl_s=600)
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="https://test",
        headers={"Origin": get_settings().PUBLIC_BASE_URL},
        cookies={"sid": sid},
    ) as c:
        yield Env(app, c, redis, session, cg, user.id)
    await upstream.aclose()


async def add_tokens(env: Env, mints: list[str], tracking: TokenTracking) -> None:
    for i, m in enumerate(mints):
        env.session.add(
            Token(
                mint=m,
                coingecko_id=f"id-{m[:6].lower()}",
                symbol=f"T{i}",
                name=f"Token {i}",
                tracking=tracking,
            )
        )
    await env.session.flush()


async def test_watchlist_requires_auth_401(env: Env) -> None:
    m = mint(1)
    async with AsyncClient(
        transport=ASGITransport(app=env.app),
        base_url="https://test",
        headers={"Origin": get_settings().PUBLIC_BASE_URL},
    ) as anon:
        assert (await anon.get("/api/v1/watchlist")).status_code == 401
        assert (await anon.put(f"/api/v1/watchlist/{m}")).status_code == 401
        assert (await anon.delete(f"/api/v1/watchlist/{m}")).status_code == 401
        assert (await anon.get("/api/v1/reports?mine=1")).status_code == 401
    # Mutations also need a same-origin request, even when signed in.
    r = await env.http.put(f"/api/v1/watchlist/{m}", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and r.json() == {"error": "cross_origin"}


async def test_add_is_idempotent(env: Env) -> None:
    m = mint(1)
    await add_tokens(env, [m], TokenTracking.none)
    for _ in range(2):
        assert (await env.http.put(f"/api/v1/watchlist/{m}")).status_code == 204
    count = await env.session.scalar(
        select(func.count()).select_from(WatchlistItem).where(WatchlistItem.user_id == env.user_id)
    )
    assert count == 1
    assert (await env.http.get("/api/v1/watchlist/mints")).json() == {"mints": [m], "max": 50}
    for _ in range(2):  # deleting an absent item is also fine
        assert (await env.http.delete(f"/api/v1/watchlist/{m}")).status_code == 204
    assert (await env.http.get("/api/v1/watchlist/mints")).json() == {"mints": [], "max": 50}


async def test_max_50_items_per_user(env: Env) -> None:
    mints = [mint(i) for i in range(51)]
    await add_tokens(env, mints, TokenTracking.none)
    for m in mints[:50]:
        assert (await env.http.put(f"/api/v1/watchlist/{m}")).status_code == 204
    r = await env.http.put(f"/api/v1/watchlist/{mints[50]}")
    assert r.status_code == 409 and r.json() == {"error": "watchlist_full"}
    # Re-adding a mint already on the list is not "adding": still fine at the cap.
    assert (await env.http.put(f"/api/v1/watchlist/{mints[0]}")).status_code == 204
    await env.http.delete(f"/api/v1/watchlist/{mints[0]}")
    assert (await env.http.put(f"/api/v1/watchlist/{mints[50]}")).status_code == 204


async def test_watchlist_returns_rows_for_uncapped_mints_on_demand(env: Env) -> None:
    m = mint(7)
    await add_tokens(env, [m], TokenTracking.none)  # not core, not in the capped watch set
    env.session.add(WatchlistItem(user_id=env.user_id, mint=m))
    await env.session.flush()
    cg_id = f"id-{m[:6].lower()}"
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{BASE}/coins/markets").mock(
            return_value=Response(200, json=[market_row(cg_id, 42)])
        )
        router.get(f"{OC}/tokens/multi/{m}").mock(
            return_value=Response(
                200,
                json={
                    "data": [
                        {
                            "id": f"solana_{m}",
                            "type": "token",
                            "attributes": {"address": m, "symbol": "T0", "price_usd": "1.5"},
                        }
                    ]
                },
            )
        )
        r = await env.http.get("/api/v1/watchlist")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["max"] == 50 and len(body["items"]) == 1
    row = body["items"][0]
    assert row["mint"] == m and row["market"]["market_cap_rank"] == 42
    assert row["onchain"] is not None and row["market_as_of"] is not None


async def test_reports_mine_lists_only_own_reports(env: Env) -> None:
    from datetime import UTC, datetime

    from app.models import Report

    now = datetime.now(UTC)
    payload = {
        "title": "T",
        "subject": {"mint": mint(1), "symbol": "T", "name": "Token"},
    }
    for slug, owner in (("a-20261204-aaaaaa", env.user_id), ("b-20261204-bbbbbb", None)):
        env.session.add(
            Report(
                slug=slug,
                subject_mint=mint(1),
                generated_at=now,
                data_as_of=now,
                methodology_version="1",
                payload=payload,
                created_ip_hash="x",
                created_by=owner,
            )
        )
    await env.session.flush()
    r = await env.http.get("/api/v1/reports?mine=1")
    assert r.status_code == 200, r.text
    assert [i["slug"] for i in r.json()["items"]] == ["a-20261204-aaaaaa"]
    assert r.headers["cache-control"] == "private, no-store"
    assert (await env.http.get("/api/v1/reports")).json()["total"] == 2


async def test_watchlist_source_groups_by_mint(env: Env) -> None:
    from app.worker.jobs import watchlist_source

    other = User()
    env.session.add(other)
    await env.session.flush()
    a, b = mint(1), mint(2)
    for uid, m in ((env.user_id, a), (other.id, a), (env.user_id, b)):
        env.session.add(WatchlistItem(user_id=uid, mint=m))
    await env.session.flush()
    got = {m: n for m, n, _ in await watchlist_source(env.session)}
    assert got == {a: 2, b: 1}


async def test_alerts_route_requires_auth_401(env: Env) -> None:
    async with AsyncClient(transport=ASGITransport(app=env.app), base_url="https://test") as anon:
        assert (await anon.get("/api/v1/watchlist/alerts")).status_code == 401


async def test_alerts_route_returns_own_mints_last_7_days_newest_first(env: Env) -> None:
    from datetime import UTC, datetime, timedelta

    from app.models import Observation

    mine, theirs = mint(1), mint(2)
    await add_tokens(env, [mine, theirs], TokenTracking.core)
    await env.http.put(f"/api/v1/watchlist/{mine}")
    now = datetime.now(UTC)

    def obs(m: str, kind: str, age: timedelta, evidence: dict[str, Any]) -> Observation:
        return Observation(
            subject_type="token",
            subject_id=m,
            kind=kind,
            observed_at=now - age,
            methodology_version="t",
            source="coingecko",
            evidence=evidence,
        )

    env.session.add_all(
        [
            obs(mine, "alert.volume_surge", timedelta(hours=5), {"multiple": 3.4}),
            obs(mine, "alert.liquidity_drop", timedelta(hours=1), {"drop_pct": 23.0}),
            obs(mine, "alert.volume_surge", timedelta(days=8), {"multiple": 9.0}),  # too old
            obs(theirs, "alert.volume_surge", timedelta(hours=1), {"multiple": 5.0}),
            obs(mine, "token.wallet_concentration", timedelta(hours=1), {}),  # not an alert
        ]
    )
    await env.session.flush()
    r = await env.http.get("/api/v1/watchlist/alerts")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    items = r.json()["items"]
    assert [i["kind"] for i in items] == ["alert.liquidity_drop", "alert.volume_surge"]
    assert all(i["mint"] == mine and i["symbol"] == "T0" for i in items)
    assert items[0]["sentence"].startswith("Total pool liquidity reported by CoinGecko fell 23%")
    assert items[1]["evidence"] == {"multiple": 3.4}
