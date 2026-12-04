import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import respx
from httpx import Response
from sqlalchemy import select, update

import tests.integration.test_api_read as api
from app.config import get_settings
from app.models import Report, Token, TokenTracking
from tests.conftest import load_fixture
from tests.integration.test_api_read import BASE, JUP, JUP_ID, OC, Env
from tests.support import market_row, mint

env = api.env  # reuse the API test fixtures
jup_token = api.jup_token

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]


def origin() -> dict[str, str]:
    return {"Origin": get_settings().PUBLIC_BASE_URL}


@contextmanager
def jup_upstream() -> Iterator[respx.MockRouter]:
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
        yield router


async def create(env: Env, mint_: str = JUP, headers: dict[str, str] | None = None) -> Any:
    return await env.http.post(
        f"/api/v1/reports/token/{mint_}", headers=origin() if headers is None else headers
    )


async def test_create_report_returns_slug_and_persists(env: Env, jup_token: Token) -> None:
    env.session.add(jup_token)
    await env.session.flush()
    with jup_upstream():
        r = await create(env)
    assert r.status_code == 201, r.text
    slug = r.json()["slug"]
    assert slug.startswith("jup-") and len(slug.split("-")[1]) == 8
    row = (await env.session.execute(select(Report).where(Report.slug == slug))).scalar_one()
    assert row.subject_mint == JUP and row.methodology_version == "1.3"
    assert row.created_ip_hash and len(row.created_ip_hash) == 64
    assert "127.0.0.1" not in row.created_ip_hash and row.created_by is None
    ids = [s["id"] for s in row.payload["sections"]]
    assert ids == ["summary", "market", "performance", "liquidity", "activity", "notes"]
    assert row.payload["schema_version"] == 2
    assert row.data_as_of <= row.generated_at


async def test_get_report_returns_stored_payload_without_upstream_calls(
    env: Env, jup_token: Token
) -> None:
    env.session.add(jup_token)
    await env.session.flush()
    with jup_upstream():
        slug = (await create(env)).json()["slug"]
    row = (await env.session.execute(select(Report).where(Report.slug == slug))).scalar_one()
    with respx.mock(assert_all_mocked=True, assert_all_called=False) as router:  # zero routes
        r = await env.http.get(f"/api/v1/reports/{slug}")
        assert router.calls.call_count == 0
    assert r.status_code == 200
    body = r.json()
    assert body["slug"] == slug
    assert body["payload"] == row.payload  # verbatim
    refs = {
        ref for sec in body["payload"]["sections"] for s in sec["statements"] for ref in s["refs"]
    }
    assert refs <= set(body["payload"]["values"])


async def test_token_report_slug_unique(env: Env, jup_token: Token) -> None:
    env.session.add(jup_token)
    await env.session.flush()
    with jup_upstream():
        a = (await create(env)).json()["slug"]
        b = (await create(env)).json()["slug"]
    assert a != b


async def test_report_create_rate_limited(env: Env, jup_token: Token) -> None:
    env.session.add(jup_token)
    await env.session.flush()
    with jup_upstream():
        codes = [(await create(env)).status_code for _ in range(6)]
    assert codes == [201] * 5 + [429]


async def test_report_create_cross_origin_403(env: Env, jup_token: Token) -> None:
    env.session.add(jup_token)
    await env.session.flush()
    with respx.mock(assert_all_called=False) as router:
        for headers in ({"Origin": "https://evil.example"}, {}, {"Origin": "null"}):
            r = await create(env, headers=headers)
            assert r.status_code == 403 and r.json() == {"error": "cross_origin"}, headers
        assert router.calls.call_count == 0
    count = (await env.session.execute(select(Report))).scalars().all()
    assert count == []


@pytest.mark.parametrize("bad", ["abc", "0" * 44, "😀" * 10, "A" * 100])
async def test_report_create_invalid_mint_422_no_upstream(env: Env, bad: str) -> None:
    with respx.mock(assert_all_called=False) as router:
        r = await create(env, bad)
        assert r.status_code == 422
        assert router.calls.call_count == 0


async def test_get_report_404(env: Env) -> None:
    for slug in (
        "jup-20261209-abcdef",
        "BAD",
        "jup-20261209-ABCDEF",
        "jup_20261209-abcdef",
        "x" * 40,
    ):
        with respx.mock(assert_all_called=False) as router:
            r = await env.http.get(f"/api/v1/reports/{slug}")
            assert r.status_code == 404, slug
            assert r.json() == {"error": "not_found"}
            assert router.calls.call_count == 0


async def test_reports_index_newest_first_and_paginated(env: Env, jup_token: Token) -> None:
    env.session.add(jup_token)
    await env.session.flush()
    slugs = []
    with jup_upstream():
        for _ in range(3):
            slugs.append((await create(env)).json()["slug"])
    base = datetime(2026, 12, 9, tzinfo=UTC)
    for i, slug in enumerate(slugs):  # slugs[0] oldest
        await env.session.execute(
            update(Report).where(Report.slug == slug).values(generated_at=base + timedelta(hours=i))
        )
    with respx.mock(assert_all_called=False) as router:
        first = await env.http.get("/api/v1/reports", params={"per_page": 2})
        second = await env.http.get("/api/v1/reports", params={"per_page": 2, "page": 2})
        assert router.calls.call_count == 0
        bad = await env.http.get("/api/v1/reports", params={"per_page": 51})
    assert [i["slug"] for i in first.json()["items"]] == [slugs[2], slugs[1]]
    assert [i["slug"] for i in second.json()["items"]] == [slugs[0]]
    assert first.json()["total"] == 3 and first.json()["per_page"] == 2
    item = first.json()["items"][0]
    assert item["subject"]["symbol"] == "JUP" and item["title"] and item["data_as_of"]
    assert bad.status_code == 422


async def test_report_payload_has_no_api_key(env: Env, jup_token: Token) -> None:
    env.session.add(jup_token)
    await env.session.flush()
    with jup_upstream():
        slug = (await create(env)).json()["slug"]
    row = (await env.session.execute(select(Report).where(Report.slug == slug))).scalar_one()
    blob = json.dumps(row.payload) + (await env.http.get(f"/api/v1/reports/{slug}")).text
    assert (
        "test-key" not in blob and get_settings().COINGECKO_API_KEY.get_secret_value() not in blob
    )
    assert "pro-api.coingecko.com" not in blob


async def test_report_unknown_token_404_and_all_unavailable_503(env: Env) -> None:
    unknown = mint(77)
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{OC}/tokens/{unknown}").mock(return_value=Response(404, json={}))
        r = await create(env, unknown)
    assert r.status_code == 404
    env.session.add(Token(mint=mint(78), symbol="ZZZ", name="Zzz", tracking=TokenTracking.none))
    await env.session.flush()
    with respx.mock(assert_all_called=False) as router:
        router.route().mock(return_value=Response(500))
        r = await create(env, mint(78))
    assert r.status_code == 503 and r.json() == {"error": "upstream_unavailable"}
    assert (await env.session.execute(select(Report))).scalars().all() == []


async def test_report_liquidity_matches_token_page_indicator(env: Env, jup_token: Token) -> None:
    """The token page's liquidity panel and its indicator come from one pool set."""
    env.session.add(jup_token)
    await env.session.flush()
    with jup_upstream():
        detail = (await env.http.get(f"/api/v1/tokens/{JUP}")).json()
        slug = (await create(env)).json()["slug"]
    liq = detail["liquidity"]
    assert liq["top_pool_share"] == pytest.approx(detail["indicators"]["top_pool_share"]["value"])
    row = (await env.session.execute(select(Report).where(Report.slug == slug))).scalar_one()
    assert row.payload["values"]["top_pool_share"] == pytest.approx(liq["top_pool_share"])


async def test_report_created_while_signed_in_records_the_user(env: Env, jup_token: Token) -> None:
    from app.auth.sessions import create_session
    from app.models import User

    env.session.add_all([jup_token, user := User()])
    await env.session.flush()
    sid = await create_session(env.redis, user_id=user.id, address="a" * 44, ttl_s=600)
    with jup_upstream():
        r = await env.http.post(
            f"/api/v1/reports/token/{JUP}", headers={**origin(), "Cookie": f"sid={sid}"}
        )
    assert r.status_code == 201, r.text
    row = (await env.session.execute(select(Report))).scalars().one()
    assert row.created_by == user.id
