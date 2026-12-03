import os

import pytest
import respx
from httpx import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.coingecko import UpstreamBadRequest
from app.models import Token, TokenTracking
from app.services.registry import resolve_mint
from tests.conftest import load_fixture
from tests.support import BASE, make_client, mint

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]

UNLISTED = "F48FcVZSX7yj17mN8ig4GQKY6gM4QK3gzRgxTrTegam4"


async def test_resolve_unknown_mint_creates_untracked_row(session: AsyncSession) -> None:
    client, _redis, _settings, _http = make_client()
    url = f"{BASE}/onchain/networks/solana/tokens/{UNLISTED}"
    with respx.mock(assert_all_called=False) as router:
        route = router.get(url).mock(
            return_value=Response(200, json=load_fixture("onchain_token_onchain_only"))
        )
        token = await resolve_mint(session, client, UNLISTED)
        assert token is not None
        assert token.mint == UNLISTED
        assert token.symbol == "Warren"
        assert token.name == "Warren Currency"
        assert token.tracking == TokenTracking.none
        assert token.coingecko_id is None
        # second call is served from the DB: no new upstream call
        again = await resolve_mint(session, client, UNLISTED)
        assert again is not None
        assert route.call_count == 1


async def test_resolve_known_mint_makes_no_upstream_call(session: AsyncSession) -> None:
    client, _redis, _settings, _http = make_client()
    session.add(Token(mint=mint(1), symbol="K", name="Known"))
    await session.flush()
    with respx.mock(assert_all_called=False) as router:
        token = await resolve_mint(session, client, mint(1))
        assert token is not None and token.name == "Known"
        assert len(router.calls) == 0


async def test_resolve_upstream_404_returns_none(session: AsyncSession) -> None:
    client, _redis, _settings, _http = make_client()
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{BASE}/onchain/networks/solana/tokens/{mint(2)}").mock(
            return_value=Response(404, json={"error": "not found"})
        )
        assert await resolve_mint(session, client, mint(2)) is None


async def test_resolve_other_upstream_4xx_propagates(session: AsyncSession) -> None:
    client, _redis, _settings, _http = make_client()
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{BASE}/onchain/networks/solana/tokens/{mint(3)}").mock(
            return_value=Response(401, json={})
        )
        with pytest.raises(UpstreamBadRequest):
            await resolve_mint(session, client, mint(3))
