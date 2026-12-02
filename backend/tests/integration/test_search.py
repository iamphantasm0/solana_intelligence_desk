# ruff: noqa: F811  (the shared `env` fixture is imported from test_api_read)
import os

import pytest
import respx
from httpx import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Token, TokenTracking
from tests.conftest import load_fixture
from tests.integration.test_api_read import (  # noqa: F401  (env is a fixture)
    JUP,
    JUP_ID,
    OC,
    POOL,
    WARREN,
    Env,
    env,
)
from tests.support import BASE

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]


async def _seed(session: AsyncSession, *tokens: Token) -> None:
    session.add_all(tokens)
    await session.flush()


def _jup() -> Token:
    return Token(
        mint=JUP,
        coingecko_id=JUP_ID,
        symbol="JUP",
        name="Jupiter",
        tracking=TokenTracking.core,
        market_cap_rank=77,
    )


async def test_search_by_symbol_local_first(env: Env) -> None:
    others = [
        Token(mint=f"{'1' * 31}{c}", symbol=f"JUP{c}", name=f"Other {c}", market_cap_rank=500 + i)
        for i, c in enumerate("ABCD")
    ]
    await _seed(env.session, _jup(), *others)
    with respx.mock(assert_all_called=False) as router:
        r = await env.http.get("/api/v1/search", params={"q": "jup"})
        assert [c for c in router.calls if "/search" in c.request.url.path] == []
        assert router.calls.call_count == 0
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["kind"] == "text" and b["query"] == "jup" and b["pools"] == []
    assert b["tokens"][0]["mint"] == JUP  # exact symbol match first
    assert b["tokens"][0]["tracking"] == "core" and b["tokens"][0]["market_cap_rank"] == 77
    assert len(b["tokens"]) == 5


async def test_search_by_mint_resolves(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        route = router.get(f"{OC}/tokens/{WARREN}").mock(
            return_value=Response(200, json=load_fixture("onchain_token_onchain_only"))
        )
        r = await env.http.get("/api/v1/search", params={"q": f" {WARREN} "})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["kind"] == "address" and b["query"] == WARREN and b["pools"] == []
    assert [t["mint"] for t in b["tokens"]] == [WARREN]
    assert b["tokens"][0]["tracking"] == "none" and b["tokens"][0]["symbol"] == "Warren"
    assert route.call_count == 1


async def test_search_pool_address_and_unknown_address(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{OC}/tokens/{POOL}").mock(return_value=Response(404, json={"x": 1}))
        router.get(f"{OC}/pools/{POOL}").mock(
            return_value=Response(200, json=load_fixture("onchain_pool_include"))
        )
        r = await env.http.get("/api/v1/search", params={"q": POOL})
        other = "11111111111111111111111111111112"
        router.get(f"{OC}/tokens/{other}").mock(return_value=Response(404, json={"x": 1}))
        router.get(f"{OC}/pools/{other}").mock(return_value=Response(404, json={"x": 1}))
        none = await env.http.get("/api/v1/search", params={"q": other})
    b = r.json()
    assert r.status_code == 200 and b["kind"] == "address" and b["tokens"] == []
    assert b["pools"][0]["address"] == POOL and b["pools"][0]["name"] == "MONERO / SOL"
    assert none.status_code == 200
    assert none.json() == {"query": other, "kind": "address", "tokens": [], "pools": []}


async def test_invalid_address_no_upstream_call(env: Env) -> None:
    # Looks like an address but contains 0, O, I and l (not base58): documented behaviour is
    # 200 with empty results (kind "address") and no upstream call.
    bad = ("0OIl" * 11)[:44]
    with respx.mock(assert_all_called=False) as router:
        r = await env.http.get("/api/v1/search", params={"q": bad})
        assert router.calls.call_count == 0
    assert r.status_code == 200
    assert r.json() == {"query": bad, "kind": "address", "tokens": [], "pools": []}


@pytest.mark.parametrize(
    "q",
    [
        "\U0001f680",
        "a" * 65,
        "x",
        " a ",
        "",
        "50%25",
        "it's",
        'a"b',
        "ju\x00p",
        "a\tb",
        "a/b",
        "a;b",
    ],
)
async def test_emoji_and_long_query_422(env: Env, q: str) -> None:
    with respx.mock(assert_all_called=False) as router:
        r = await env.http.get("/api/v1/search", params={"q": q})
        assert router.calls.call_count == 0
    assert r.status_code == 422, q


async def test_search_missing_q_422(env: Env) -> None:
    assert (await env.http.get("/api/v1/search")).status_code == 422


async def test_search_fallback_to_coingecko_when_few_local(env: Env) -> None:
    # ZZZ is only reachable through CoinGecko's /search (its id is in the results, its text
    # does not match "jup"); other ids from the response are unknown locally and dropped.
    zzz = Token(
        mint="Z" * 32, coingecko_id="jupusd", symbol="ZZZ", name="Zed", tracking=TokenTracking.none
    )
    await _seed(env.session, _jup(), zzz)
    with respx.mock(assert_all_called=False) as router:
        route = router.get(f"{BASE}/search").mock(
            return_value=Response(200, json=load_fixture("search_jup"))
        )
        pools = router.get(f"{BASE}/onchain/search/pools").mock(return_value=Response(200, json={}))
        r = await env.http.get("/api/v1/search", params={"q": "jup"})
    assert r.status_code == 200, r.text
    assert route.call_count == 1 and pools.call_count == 0
    assert [t["mint"] for t in r.json()["tokens"]] == [JUP, "Z" * 32]  # deduped, local first


async def test_search_pool_fallback_when_no_tokens(env: Env) -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{BASE}/search").mock(return_value=Response(200, json={"coins": []}))
        router.get(f"{BASE}/onchain/search/pools").mock(
            return_value=Response(200, json=load_fixture("onchain_search_pools_bonk"))
        )
        r = await env.http.get("/api/v1/search", params={"q": "bonk"})
    b = r.json()
    assert r.status_code == 200 and b["tokens"] == []
    assert 0 < len(b["pools"]) <= 5
    assert b["pools"][0]["address"] and b["pools"][0]["name"] == "Bonk / USDC"


async def test_search_upstream_failure_returns_local_only(env: Env) -> None:
    await _seed(env.session, _jup())
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{BASE}/search").mock(return_value=Response(500, text="boom"))
        router.get(f"{BASE}/onchain/search/pools").mock(return_value=Response(500, text="boom"))
        r = await env.http.get("/api/v1/search", params={"q": "jup"})
        none = await env.http.get("/api/v1/search", params={"q": "nomatchatall"})
    assert r.status_code == 200, r.text
    assert [t["mint"] for t in r.json()["tokens"]] == [JUP]
    assert none.status_code == 200 and none.json()["tokens"] == [] and none.json()["pools"] == []
