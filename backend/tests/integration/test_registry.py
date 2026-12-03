import os
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import respx
from httpx import Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Token, TokenTracking
from app.services.registry import WSOL_MINT, refresh_token_registry, refresh_watch_set
from tests.support import BASE, coins_list, make_client, market_row, mint

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]


def _mock(router: respx.MockRouter, n_coins: int, markets: list[dict[str, Any]]) -> None:
    router.get(f"{BASE}/coins/list").mock(return_value=Response(200, json=coins_list(n_coins)))
    router.get(f"{BASE}/coins/markets").mock(return_value=Response(200, json=markets))


async def _by_tracking(session: AsyncSession, t: TokenTracking) -> set[str]:
    rows = await session.execute(select(Token.mint).where(Token.tracking == t))
    return set(rows.scalars().all())


async def test_registry_maps_solana_to_wsol_and_skips_wrapped_solana(session: AsyncSession) -> None:
    client, _redis, settings, _http = make_client()
    with respx.mock(assert_all_called=False) as router:
        _mock(router, 3, [market_row("coin0", 1), market_row("solana", 2)])
        await refresh_token_registry(session, client, settings)
    sol = await session.get(Token, WSOL_MINT)
    assert sol is not None
    assert sol.coingecko_id == "solana"
    assert sol.symbol == "SOL"
    assert sol.tracking == TokenTracking.core
    ids = set((await session.execute(select(Token.coingecko_id))).scalars().all())
    assert "wrapped-solana" not in ids
    assert (await session.scalar(select(func.count()).select_from(Token))) == 4  # 3 + SOL


async def test_registry_duplicate_mint_keeps_first_and_moved_id_is_safe(
    session: AsyncSession,
) -> None:
    client, _redis, settings, _http = make_client()
    coins = coins_list(2)
    coins.insert(1, {"id": "dupe", "symbol": "d", "name": "Dupe", "platforms": {"solana": mint(0)}})
    # an id that already lives on another mint in the DB must move, not violate UNIQUE
    session.add(Token(mint=mint(50), coingecko_id="coin1", symbol="OLD", name="Old"))
    await session.flush()
    with respx.mock(assert_all_called=False) as router:
        router.get(f"{BASE}/coins/list").mock(return_value=Response(200, json=coins))
        router.get(f"{BASE}/coins/markets").mock(return_value=Response(200, json=[]))
        await refresh_token_registry(session, client, settings)
    assert (await session.get(Token, mint(0))).coingecko_id == "coin0"  # type: ignore[union-attr]
    assert (await session.get(Token, mint(1))).coingecko_id == "coin1"  # type: ignore[union-attr]
    assert (await session.get(Token, mint(50))).coingecko_id is None  # type: ignore[union-attr]


async def test_core_set_is_at_most_100_with_sol(session: AsyncSession) -> None:
    client, _redis, settings, _http = make_client()
    session.add_all(
        [
            Token(mint=mint(900), symbol="OLD", name="Old", tracking=TokenTracking.core),
            Token(mint=mint(901), symbol="WCH", name="Watch", tracking=TokenTracking.watch),
        ]
    )
    await session.flush()
    # 100 rows: one without a mint (ghost), SOL in the middle -> 99 resolvable
    markets = [market_row("ghost", 1)]
    markets += [market_row(f"coin{i}", i + 2) for i in range(50)]
    markets += [market_row("solana", 60)]
    markets += [market_row(f"coin{i}", i + 61) for i in range(50, 98)]
    assert len(markets) == 100
    with respx.mock(assert_all_called=False) as router:
        _mock(router, 150, markets)
        core = await refresh_token_registry(session, client, settings)
    assert len(core) == 99 <= settings.CORE_SET_SIZE
    assert WSOL_MINT in core
    core_in_db = await _by_tracking(session, TokenTracking.core)
    assert core_in_db == set(core)
    assert mint(900) not in core_in_db  # old core demoted
    assert (await session.get(Token, mint(900))).tracking == TokenTracking.none  # type: ignore[union-attr]
    assert (await session.get(Token, mint(901))).tracking == TokenTracking.watch  # type: ignore[union-attr]
    first = await session.get(Token, mint(0))
    assert first is not None
    assert first.market_cap_rank == 2
    assert first.image_url == "https://img/coin0.png"


async def test_sol_replaces_last_when_absent(session: AsyncSession) -> None:
    client, _redis, settings, _http = make_client()
    markets = [market_row(f"coin{i}", i + 1) for i in range(100)]
    with respx.mock(assert_all_called=False) as router:
        _mock(router, 120, markets)
        core = await refresh_token_registry(session, client, settings)
    assert len(core) == 100
    assert core[-1] == WSOL_MINT
    assert mint(99) not in core
    assert mint(98) in core
    assert len(await _by_tracking(session, TokenTracking.core)) == 100


async def test_watch_set_capped_at_50(session: AsyncSession) -> None:
    session.add_all(
        [
            Token(
                mint=mint(i),
                symbol=f"T{i}",
                name=f"T{i}",
                tracking=TokenTracking.core if i < 5 else TokenTracking.none,
            )
            for i in range(80)
        ]
        + [Token(mint=mint(500), symbol="STALE", name="stale", tracking=TokenTracking.watch)]
    )
    await session.flush()
    base = datetime(2026, 12, 1, tzinfo=UTC)
    # mint(i): watcher count falls with i, ties broken by recency; first 5 are core
    watchlisted = [(mint(i), 100 - i, base + timedelta(minutes=i)) for i in range(80)]
    watchlisted.append((mint(9999), 999, base))  # unknown to the registry -> ignored
    chosen = await refresh_watch_set(session, watchlisted, 50)
    assert len(chosen) == 50
    assert chosen == [mint(i) for i in range(5, 55)]
    watch = await _by_tracking(session, TokenTracking.watch)
    assert watch == set(chosen)  # the stale watch row went back to none
    assert (await session.get(Token, mint(500))).tracking == TokenTracking.none  # type: ignore[union-attr]
    assert not watch & await _by_tracking(session, TokenTracking.core)


async def test_watch_set_tiebreak_most_recent_first(session: AsyncSession) -> None:
    session.add_all([Token(mint=mint(i), symbol=f"T{i}", name="t") for i in range(3)])
    await session.flush()
    base = datetime(2026, 12, 1, tzinfo=UTC)
    chosen = await refresh_watch_set(
        session,
        [(mint(0), 2, base), (mint(1), 2, base + timedelta(hours=1)), (mint(2), 1, base)],
        2,
    )
    assert chosen == [mint(1), mint(0)]


async def test_stablecoin_flags_set_for_tracked_tokens(session: AsyncSession) -> None:
    from app.services.stablecoins import refresh_stablecoin_flags
    from tests.conftest import load_fixture

    client, _redis, _settings, _http = make_client()
    session.add_all(
        [
            Token(
                mint=mint(1),
                coingecko_id="tether",
                symbol="USDT",
                name="T",
                tracking=TokenTracking.core,
            ),
            Token(
                mint=mint(2),
                coingecko_id="usds",
                symbol="USDS",
                name="S",
                tracking=TokenTracking.watch,
            ),
            Token(
                mint=mint(3),
                coingecko_id="usdy",
                symbol="USDY",
                name="Y",
                tracking=TokenTracking.core,
            ),
            Token(
                mint=mint(4),
                coingecko_id="jup",
                symbol="JUP",
                name="J",
                tracking=TokenTracking.core,
            ),
            Token(
                mint=mint(7),
                coingecko_id="hashnote-usyc",
                symbol="USYC",
                name="U",
                tracking=TokenTracking.core,
            ),
            Token(
                mint=mint(8),
                coingecko_id="ondo-us-dollar-yield",
                symbol="OUSG",
                name="O",
                tracking=TokenTracking.core,
            ),
            Token(mint=mint(5), symbol="NOID", name="N", tracking=TokenTracking.core),
            Token(mint=mint(6), coingecko_id="usd-coin", symbol="USDC", name="C"),  # untracked
        ]
    )
    await session.flush()
    pages = {
        "stablecoins": load_fixture("coins_markets_category_stablecoins"),
        "yield-bearing-stablecoins": [{"id": "usdy"}],
        "tokenized-treasuries": [{"id": "hashnote-usyc"}],
        "tokenized-money-market-fund-mmfs": [{"id": "ondo-us-dollar-yield"}],
    }

    def respond(request: Any) -> Response:
        return Response(200, json=pages.get(request.url.params["category"], []))

    with respx.mock(assert_all_called=False) as router:
        route = router.get(f"{BASE}/coins/markets").mock(side_effect=respond)
        flagged = await refresh_stablecoin_flags(session, client)
    assert route.call_count == 7  # one short page per category: 2 stablecoin + 5 stable-value
    categories = {c.request.url.params["category"] for c in route.calls}
    assert categories >= {"tokenized-treasuries", "tokenized-private-credit"}
    assert flagged == 5
    got = {
        t.symbol: (t.is_stablecoin, t.is_yield_stable, t.is_stable_value)
        for t in (await session.execute(select(Token))).scalars()
    }
    assert got == {
        "USDT": (True, False, False),
        "USDS": (True, False, False),
        "USDY": (False, True, False),
        "USYC": (False, False, True),
        "OUSG": (False, False, True),
        "JUP": (False, False, False),
        "NOID": (None, None, None),  # no CoinGecko id: unknown, the behaviour rules apply
        "USDC": (None, None, None),  # not tracked: untouched
    }
