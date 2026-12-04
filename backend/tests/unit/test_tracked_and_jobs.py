import re
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import respx
from httpx import Request, Response

from app.coingecko import UpstreamUnavailable
from app.domain.schemas import MarketQuote, OnchainStats
from app.models import Token
from app.services import tracked
from app.services.registry import resolve_mint
from app.services.tracked import (
    UniverseCapExceeded,
    assert_universe_cap,
    build_onchain_items,
    read_tracked,
    tracked_age,
)
from app.worker import jobs
from tests.conftest import load_fixture
from tests.support import BASE, make_budget, make_client, make_settings, mint

NOW = datetime(2026, 12, 2, 18, 0, tzinfo=UTC)
MULTI_RE = re.compile(rf"^{re.escape(BASE)}/onchain/networks/solana/tokens/multi/.+")


def test_watch_refresh_cap_defaults_to_ten() -> None:
    assert make_settings().WATCH_REFRESH_CAP == 10


def test_scheduled_universe_never_exceeds_core_plus_watch_cap() -> None:
    s = make_settings()  # defaults: 100 core + 10 watch
    assert_universe_cap(100, 10, s)
    assert_universe_cap(99, 0, s)
    with pytest.raises(UniverseCapExceeded):
        assert_universe_cap(100, 11, s)
    with pytest.raises(UniverseCapExceeded):
        assert_universe_cap(101, 10, s)
    with pytest.raises(UniverseCapExceeded):
        assert_universe_cap(150, 1, make_settings(CORE_SET_SIZE=120, WATCH_REFRESH_CAP=30))


async def test_onchain_batches_respect_measured_limit() -> None:
    client, _redis, _settings, _http = make_client()
    mints = [mint(i) for i in range(120)]

    def respond(request: Request) -> Response:
        return Response(200, json={"data": [], "included": []})

    with respx.mock(assert_all_called=False) as router:
        route = router.get(url__regex=MULTI_RE).mock(side_effect=respond)
        await build_onchain_items("core", client, mints)
    assert route.call_count == 3
    sizes = [len(c.request.url.path.rsplit("/", 1)[1].split(",")) for c in route.calls]
    assert sizes == [50, 50, 20]
    assert all(s <= 50 for s in sizes)


async def test_scheduled_job_bypasses_fresh_cache() -> None:
    client, _redis, settings, _http = make_client()
    mints = [mint(i) for i in range(3)]
    market = re.compile(rf"^{re.escape(BASE)}/coins/markets")
    with respx.mock(assert_all_called=False) as router:
        onchain_route = router.get(url__regex=MULTI_RE).mock(
            return_value=Response(200, json={"data": [], "included": []})
        )
        market_route = router.get(url__regex=market).mock(return_value=Response(200, json=[]))
        for _ in range(2):  # a second run inside the fresh TTL must still hit upstream
            await build_onchain_items("core", client, mints)
            await tracked.build_market_items("core", client, {"c1": mints[0]}, settings)
            await tracked.build_market_items("watch", client, {"c1": mints[0]}, settings)
    assert onchain_route.call_count == 2
    assert market_route.call_count == 4


async def test_multi_missing_addresses_yield_null_onchain() -> None:
    client, redis, _settings, _http = make_client()
    raw = load_fixture("onchain_tokens_multi_top_pools")
    present = [t["attributes"]["address"] for t in raw["data"]]
    ghost = mint(777)
    with respx.mock(assert_all_called=False) as router:
        router.get(url__regex=MULTI_RE).mock(return_value=Response(200, json=raw))
        built_at, items = await build_onchain_items("core", client, [*present, ghost])
    assert ghost not in items and set(items) == set(present)
    await tracked._write(redis, "core", "onchain", built_at, items)  # type: ignore[arg-type]
    rows = await read_tracked(
        redis,
        "core",
        [
            Token(mint=present[0], symbol="SOL", name="Solana"),
            Token(mint=ghost, symbol="G", name="G"),
        ],
        built_at + timedelta(seconds=5),
    )
    assert rows[0].onchain is not None and rows[0].onchain_as_of == built_at
    assert rows[1].onchain is None and rows[1].onchain_as_of is None


@pytest.mark.parametrize(
    ("set_name", "market_policy_age", "onchain_age"),
    [("core", 30 * 60, 30 * 60), ("watch", 90 * 60, 90 * 60)],
)
async def test_tracked_part_older_than_max_stale_is_dropped(
    set_name: Any, market_policy_age: int, onchain_age: int
) -> None:
    _client, redis, _settings, _http = make_client()
    t = Token(mint=mint(1), coingecko_id="c1", symbol="C1", name="C1")
    quote = MarketQuote(coingecko_id="c1", price_usd=1.0).model_dump()
    stats = OnchainStats(price_usd=1.0).model_dump()

    async def build(market_age: int, chain_age: int) -> Any:
        await tracked._write(
            redis, set_name, "market", NOW - timedelta(seconds=market_age), {t.mint: quote}
        )
        await tracked._write(
            redis, set_name, "onchain", NOW - timedelta(seconds=chain_age), {t.mint: stats}
        )
        return (await read_tracked(redis, set_name, [t], NOW))[0]

    at_limit = await build(market_policy_age, onchain_age)  # exactly max_stale is still served
    assert at_limit.market is not None and at_limit.onchain is not None
    assert at_limit.market_as_of == NOW - timedelta(seconds=market_policy_age)

    over = await build(market_policy_age + 1, onchain_age)
    assert over.market is None and over.market_as_of is None
    assert over.onchain is not None  # parts are judged independently

    over = await build(market_policy_age, onchain_age + 1)
    assert over.market is not None
    assert over.onchain is None and over.onchain_as_of is None

    ages = await tracked_age(redis, set_name)
    assert ages["market"] == NOW - timedelta(seconds=market_policy_age)
    assert ages["onchain"] == NOW - timedelta(seconds=onchain_age + 1)


async def test_tracked_missing_parts_are_none() -> None:
    _client, redis, _settings, _http = make_client()
    rows = await read_tracked(redis, "core", [Token(mint=mint(1), symbol="A", name="A")], NOW)
    assert rows[0].market is None and rows[0].onchain is None
    assert await tracked_age(redis, "core") == {"market": None, "onchain": None}


JOB_NAMES = [
    "registry_job",
    "watch_set_job",
    "refresh_core_market",
    "refresh_core_onchain",
    "refresh_watch_rows",
]


class _NoDb:
    def __call__(self) -> Any:  # pragma: no cover - must never be reached
        raise AssertionError("job touched the database while the budget was exhausted")


async def test_jobs_skip_when_scheduled_budget_exhausted() -> None:
    client, redis, settings, _http = make_client()
    budget = make_budget(redis, settings)
    for _ in range(3):
        assert await budget.reserve("scheduled")
    capped = make_settings(CG_SCHEDULED_MONTHLY_CAP=3)
    ctx = {
        "settings": capped,
        "redis": redis,
        "client": client,
        "budget": make_budget(redis, capped),
        "sessionmaker": _NoDb(),
    }
    with respx.mock(assert_all_called=False) as router:
        for name in JOB_NAMES:
            await getattr(jobs, name)(ctx)
        assert len(router.calls) == 0


async def test_job_swallows_upstream_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    client, redis, settings, _http = make_client()

    class Session:
        async def __aenter__(self) -> "Session":
            return self

        async def __aexit__(self, *_: Any) -> None:
            return None

    async def boom(*_: Any, **__: Any) -> None:
        raise UpstreamUnavailable("coins_list")

    monkeypatch.setattr(jobs, "refresh_token_registry", boom)
    ctx = {
        "settings": settings,
        "redis": redis,
        "client": client,
        "budget": make_budget(redis, settings),
        "sessionmaker": Session,
    }
    await jobs.registry_job(ctx)  # does not raise


async def test_resolve_invalid_mint_raises_without_upstream_call() -> None:
    client, _redis, _settings, _http = make_client()
    with respx.mock(assert_all_called=False) as router:
        for bad in ["", "abc", "\U0001f680" * 40, "0" * 44, "a" * 100]:
            with pytest.raises(ValueError):
                await resolve_mint(None, client, bad)  # type: ignore[arg-type]
        assert len(router.calls) == 0
