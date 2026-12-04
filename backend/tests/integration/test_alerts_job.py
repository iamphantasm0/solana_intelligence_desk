"""evaluate_alerts and the liquidity snapshots: stored data in, observations out, no upstream."""

import os
import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import fakeredis
import pytest
import respx
from httpx import Response
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.schemas import MarketQuote
from app.intelligence.observations import record_observation
from app.models import (
    BaselineSource,
    LiquiditySnapshot,
    Observation,
    Token,
    TokenTracking,
    User,
    VolumeBaseline,
    WatchlistItem,
)
from app.services import alerts as alerts_module
from app.services import tracked
from app.services.alerts import (
    KIND_LIQUIDITY_DROP,
    KIND_VOLUME_SURGE,
    SNAPSHOT_RETENTION,
    evaluate_alerts,
    prune_liquidity_snapshots,
    recent_alerts,
)
from app.services.tracked import refresh_onchain_rows
from tests.conftest import load_fixture
from tests.support import BASE, make_client, mint

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="TEST_DATABASE_URL not set"),
]

NOW = datetime.now(UTC).replace(microsecond=0)
M = mint(1)
OTHER = mint(2)


async def _seed_token(session: AsyncSession, m: str, *, volume: float, watched: bool) -> None:
    session.add(
        Token(
            mint=m,
            coingecko_id=f"id-{m[:6]}",
            symbol="TKN",
            name="Token",
            tracking=TokenTracking.core,
        )
    )
    await session.flush()
    today = NOW.date()
    for i in range(1, 8):
        session.add(
            VolumeBaseline(
                mint=m,
                source=BaselineSource.coingecko_aggregate,
                day=today - timedelta(days=i),
                volume_usd=1_000_000.0,
            )
        )
    if watched:
        user = await session.scalar(select(User).limit(1))
        if user is None:
            user = User()
            session.add(user)
            await session.flush()
        session.add(WatchlistItem(user_id=user.id, mint=m))
    await session.flush()


async def _store_rows(redis: fakeredis.FakeAsyncRedis, volumes: dict[str, float]) -> None:
    market = {
        m: MarketQuote(coingecko_id=f"id-{m[:6]}", volume_24h_usd=v).model_dump()
        for m, v in volumes.items()
    }
    await tracked._write(redis, "core", "market", NOW, market)  # type: ignore[arg-type]


async def _snapshot(session: AsyncSession, m: str, hours_ago: float, reserve: str) -> None:
    session.add(
        LiquiditySnapshot(
            mint=m,
            captured_at=NOW - timedelta(hours=hours_ago),
            reserve_usd=Decimal(reserve),
            top_pool_reserve_usd=Decimal(reserve),
        )
    )
    await session.flush()


async def _kinds(session: AsyncSession, m: str) -> list[str]:
    rows = await session.scalars(
        select(Observation.kind).where(Observation.subject_id == m).order_by(Observation.kind)
    )
    return list(rows)


async def test_job_writes_alert_observations_from_fixtures(session: AsyncSession) -> None:
    _cg, redis, _s, _h = make_client()
    await _seed_token(session, M, volume=0, watched=True)
    await _store_rows(redis, {M: 3_500_000.0})  # vvm = 2.5
    await _snapshot(session, M, 24, "1000000")
    await _snapshot(session, M, 0.5, "700000")  # down 30%
    assert await evaluate_alerts(session, redis, NOW) == 2
    assert await _kinds(session, M) == [KIND_LIQUIDITY_DROP, KIND_VOLUME_SURGE]
    rows = {o.kind: o for o in await session.scalars(select(Observation))}
    assert rows[KIND_VOLUME_SURGE].evidence["volume_vs_median"] == pytest.approx(2.5)
    drop = rows[KIND_LIQUIDITY_DROP].evidence
    assert drop["drop_pct"] == pytest.approx(30.0)
    assert drop["current_reserve_usd"] == 700000.0 and drop["earlier_reserve_usd"] == 1000000.0
    assert "snapshot_at" in drop and "earlier_snapshot_at" in drop


async def test_second_run_is_deduped_and_a_run_after_six_hours_writes_again(
    session: AsyncSession,
) -> None:
    _cg, redis, _s, _h = make_client()
    await _seed_token(session, M, volume=0, watched=True)
    await _store_rows(redis, {M: 3_500_000.0})
    await _snapshot(session, M, 24, "1000000")
    await _snapshot(session, M, 0.5, "700000")
    assert await evaluate_alerts(session, redis, NOW) == 2
    assert await evaluate_alerts(session, redis, NOW + timedelta(minutes=30)) == 0
    # Age the observations to 7 hours old, then evaluate with the wall clock again.
    await session.execute(
        update(Observation).values(observed_at=Observation.observed_at - timedelta(hours=7))
    )
    assert await evaluate_alerts(session, redis, NOW) == 2
    count = await session.scalar(select(func.count()).select_from(Observation))
    assert count == 4


async def test_non_watchlisted_mint_gets_no_alert(session: AsyncSession) -> None:
    _cg, redis, _s, _h = make_client()
    await _seed_token(session, M, volume=0, watched=True)
    await _seed_token(session, OTHER, volume=0, watched=False)
    await _store_rows(redis, {M: 100.0, OTHER: 3_500_000.0})
    await _snapshot(session, OTHER, 24, "1000000")
    await _snapshot(session, OTHER, 0.5, "100")
    assert await evaluate_alerts(session, redis, NOW) == 0
    assert await _kinds(session, OTHER) == []


async def test_watched_mint_outside_tracked_sets_is_skipped_silently(
    session: AsyncSession,
) -> None:
    _cg, redis, _s, _h = make_client()
    await _seed_token(session, M, volume=0, watched=True)
    await session.execute(update(Token).values(tracking=TokenTracking.none))
    await _snapshot(session, M, 24, "1000000")
    await _snapshot(session, M, 0.5, "100")
    assert await evaluate_alerts(session, redis, NOW) == 0


async def test_no_comparison_snapshot_gives_no_liquidity_alert(session: AsyncSession) -> None:
    _cg, redis, _s, _h = make_client()
    await _seed_token(session, M, volume=0, watched=True)
    await _store_rows(redis, {M: 100.0})
    await _snapshot(session, M, 10, "1000000")  # too young to compare
    await _snapshot(session, M, 0.5, "100")
    assert await evaluate_alerts(session, redis, NOW) == 0


async def test_refresh_onchain_rows_writes_a_snapshot_without_extra_upstream_calls(
    session: AsyncSession,
) -> None:
    client, redis, _s, _h = make_client()
    raw = load_fixture("onchain_tokens_multi_top_pools")
    addresses = [t["attributes"]["address"] for t in raw["data"]]
    session.add_all(
        [
            Token(mint=a, symbol=f"T{i}", name=f"T{i}", tracking=TokenTracking.core)
            for i, a in enumerate(addresses)
        ]
    )
    await session.flush()
    multi = re.compile(rf"^{re.escape(BASE)}/onchain/networks/solana/tokens/multi/.+")
    with respx.mock(assert_all_called=False) as router:
        route = router.get(url__regex=multi).mock(return_value=Response(200, json=raw))
        n = await refresh_onchain_rows("core", session, client, redis)
        assert len(router.calls) == route.call_count == 1  # one batch, nothing else
    snaps = list(await session.scalars(select(LiquiditySnapshot)))
    assert n >= 1 and 1 <= len(snaps) <= n
    assert all(s.reserve_usd > 0 for s in snaps)
    assert all(s.mint != "So11111111111111111111111111111111111111112" for s in snaps)
    # Re-running with the same captured_at is a no-op rather than a key violation.
    with respx.mock(assert_all_called=False) as router:
        router.get(url__regex=multi).mock(return_value=Response(200, json=raw))
        await refresh_onchain_rows("core", session, client, redis)
    assert await session.scalar(select(func.count()).select_from(LiquiditySnapshot)) >= len(snaps)


async def test_surge_fires_at_the_unusual_multiple_boundary(session: AsyncSession) -> None:
    _cg, redis, _s, _h = make_client()
    await _seed_token(session, M, volume=0, watched=True)
    await _store_rows(redis, {M: 1_990_000.0})  # vvm = 0.99
    assert await evaluate_alerts(session, redis, NOW) == 0
    await _store_rows(redis, {M: 2_000_000.0})  # vvm = 1.0 (2x the usual day)
    assert await evaluate_alerts(session, redis, NOW) == 1


async def test_prune_deletes_old_snapshots_in_batches_and_keeps_recent_ones(
    session: AsyncSession,
) -> None:
    keep = SNAPSHOT_RETENTION.total_seconds() / 3600 - 1  # hours ago: still inside retention
    drop = SNAPSHOT_RETENTION.total_seconds() / 3600 + 1
    for i in range(7):
        await _snapshot(session, M, drop + i, "1000")
    await _snapshot(session, M, keep, "1000")
    await _snapshot(session, OTHER, 1, "1000")
    deleted = await prune_liquidity_snapshots(session, NOW, batch_size=3)
    assert deleted == 7  # three batches: 3 + 3 + 1
    left = list(await session.scalars(select(LiquiditySnapshot.mint)))
    assert sorted(left) == sorted([M, OTHER])


async def test_evaluate_alerts_prunes_even_with_an_empty_watchlist(session: AsyncSession) -> None:
    _cg, redis, _s, _h = make_client()
    await _snapshot(session, M, 24 * 9, "1000")
    await _snapshot(session, M, 1, "1000")
    assert await evaluate_alerts(session, redis, NOW) == 0
    assert await session.scalar(select(func.count()).select_from(LiquiditySnapshot)) == 1


async def test_recent_alerts_is_capped_and_keeps_the_newest(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(alerts_module, "RECENT_ALERTS_LIMIT", 3)
    ids = []
    for i in range(5):
        ids.append(
            await record_observation(
                session,
                subject_type="token",
                subject_id=M,
                kind=KIND_VOLUME_SURGE,
                value=Decimal("1.5"),
                window="24h",
                source="coingecko",
                evidence={"multiple": 2.5 + i},
            )
        )
    got = await recent_alerts(session, [M])
    assert len(got) == 3
    assert [a.id for a in got] == sorted(ids, reverse=True)[:3]
