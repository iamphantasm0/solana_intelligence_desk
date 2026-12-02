"""Volume baselines: the daily job, DB loading and on-demand baselines for untracked tokens.

Sources are never mixed. Listed tokens (with a CoinGecko id) use ``coingecko_aggregate``;
unlisted ones use ``onchain_top_pool`` (one pinned pool, stored in ``pool_address``).
"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, date, datetime

import structlog
from redis.asyncio import Redis
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.baselines import (
    Baseline,
    daily_volumes_from_market_chart,
    daily_volumes_from_pool_ohlcv,
)
from app.analytics.metrics import SOURCE_AGGREGATE, SOURCE_TOP_POOL
from app.coingecko import CoinGeckoClient, UpstreamBadRequest, UpstreamUnavailable
from app.domain.schemas import BASE_ASSET_MINTS, _id_tail, normalise_pool
from app.models import BaselineSource, Token, VolumeBaseline
from app.services.tracked import load_tokens, read_top_pools

log = structlog.get_logger(__name__)

KEEP_ROWS = 8  # days kept per (mint, source)


async def load_baselines(
    session: AsyncSession, mints: Sequence[str]
) -> dict[str, dict[str, Baseline]]:
    """{mint: {source: Baseline}} in one query."""
    if not mints:
        return {}
    stmt = (
        select(VolumeBaseline)
        .where(VolumeBaseline.mint.in_(list(mints)))
        .order_by(VolumeBaseline.mint, VolumeBaseline.source, VolumeBaseline.day)
    )
    grouped: dict[tuple[str, str], list[VolumeBaseline]] = defaultdict(list)
    for row in (await session.execute(stmt)).scalars():
        grouped[(row.mint, row.source.value)].append(row)
    out: dict[str, dict[str, Baseline]] = defaultdict(dict)
    for (mint, source), rows in grouped.items():
        out[mint][source] = Baseline(
            source=source,
            pool_address=rows[-1].pool_address,
            days=[(r.day, r.volume_usd) for r in rows],
        )
    return dict(out)


async def baselines_empty(session: AsyncSession) -> bool:
    return (await session.execute(select(VolumeBaseline.mint).limit(1))).first() is None


def baseline_for(by_source: dict[str, Baseline] | None, listed: bool) -> Baseline | None:
    """The baseline of the one source that applies to the token."""
    if not by_source:
        return None
    return by_source.get(SOURCE_AGGREGATE if listed else SOURCE_TOP_POOL)


async def fetch_listed_days(
    client: CoinGeckoClient, coingecko_id: str, now: datetime, *, scheduled: bool
) -> list[tuple[date, float]]:
    cached = await client.market_chart_daily_baseline(
        coingecko_id, "scheduled" if scheduled else "interactive", force=scheduled
    )
    return daily_volumes_from_market_chart(cached.data, now)


async def fetch_pool_days(
    client: CoinGeckoClient, pool: str, now: datetime, *, scheduled: bool
) -> list[tuple[date, float]]:
    cached = await client.pool_ohlcv_day(
        pool, "scheduled" if scheduled else "interactive", force=scheduled
    )
    return daily_volumes_from_pool_ohlcv(cached.data, now)


async def ondemand_baseline(
    client: CoinGeckoClient, coingecko_id: str | None, top_pool: str | None, now: datetime
) -> Baseline | None:
    """Baseline for an untracked token from the same endpoints, cached by their policies
    (fresh 24h). Nothing is written to the database."""
    if coingecko_id:
        days = await fetch_listed_days(client, coingecko_id, now, scheduled=False)
        return Baseline(SOURCE_AGGREGATE, None, days)
    if top_pool:
        days = await fetch_pool_days(client, top_pool, now, scheduled=False)
        return Baseline(SOURCE_TOP_POOL, top_pool, days)
    return None


async def _scheduled_top_pool(client: CoinGeckoClient, mint: str) -> str | None:
    cached = await client.onchain_token(mint, "scheduled")
    data = (cached.data or {}).get("data") or {}
    top = ((data.get("relationships") or {}).get("top_pools") or {}).get("data")
    if isinstance(top, list) and top and isinstance(top[0], dict):
        addr = _id_tail(top[0].get("id"))
        if addr:
            return addr
    pools = await client.onchain_token_pools(mint, "scheduled")
    for item in (pools.data or {}).get("data") or []:
        if isinstance(item, dict) and (addr := normalise_pool(item).address):
            return addr
    return None


async def store_days(
    session: AsyncSession,
    mint: str,
    source: BaselineSource,
    pool_address: str | None,
    days: Sequence[tuple[date, float]],
    now: datetime,
) -> None:
    """Idempotent upsert, then keep only the newest ``KEEP_ROWS`` days for (mint, source).
    For on-chain baselines a different pool than the stored one resets the history first."""
    if not days:
        return
    if source == BaselineSource.onchain_top_pool:
        stored = (
            (
                await session.execute(
                    select(VolumeBaseline.pool_address)
                    .where(VolumeBaseline.mint == mint, VolumeBaseline.source == source)
                    .distinct()
                )
            )
            .scalars()
            .all()
        )
        if any(p != pool_address for p in stored):
            log.info("baseline_pool_changed_reset", mint=mint, pool=pool_address)
            await session.execute(
                delete(VolumeBaseline).where(
                    VolumeBaseline.mint == mint, VolumeBaseline.source == source
                )
            )
    stmt = pg_insert(VolumeBaseline).values(
        [
            {
                "mint": mint,
                "source": source,
                "day": day,
                "volume_usd": vol,
                "pool_address": pool_address,
                "fetched_at": now,
            }
            for day, vol in days
        ]
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["mint", "source", "day"],
        set_={
            "volume_usd": stmt.excluded.volume_usd,
            "pool_address": stmt.excluded.pool_address,
            "fetched_at": stmt.excluded.fetched_at,
        },
    )
    await session.execute(stmt)
    cutoff = (
        await session.execute(
            select(VolumeBaseline.day)
            .where(VolumeBaseline.mint == mint, VolumeBaseline.source == source)
            .order_by(VolumeBaseline.day.desc())
            .offset(KEEP_ROWS)
            .limit(1)
        )
    ).scalar_one_or_none()
    if cutoff is not None:
        await session.execute(
            delete(VolumeBaseline).where(
                VolumeBaseline.mint == mint,
                VolumeBaseline.source == source,
                VolumeBaseline.day <= cutoff,
            )
        )


async def refresh_baselines(
    session: AsyncSession,
    client: CoinGeckoClient,
    redis: Redis,
    now: datetime | None = None,
) -> dict[str, int]:
    """Baselines for core + watch tokens (about one upstream call each). One token failing
    is logged and skipped; a spent budget propagates and ends the job (progress is kept)."""
    now = now or datetime.now(UTC)
    tokens: list[Token] = [
        *await load_tokens(session, "core"),
        *await load_tokens(session, "watch"),
    ]
    top_pools: dict[str, str] = {}
    top_pools.update(await read_top_pools(redis, "watch"))
    top_pools.update(await read_top_pools(redis, "core"))
    counts = {"listed": 0, "unlisted": 0, "skipped": 0, "failed": 0}
    for mint, cg_id in [(t.mint, t.coingecko_id) for t in tokens]:
        try:
            if cg_id:
                days = await fetch_listed_days(client, cg_id, now, scheduled=True)
                await store_days(session, mint, BaselineSource.coingecko_aggregate, None, days, now)
                counts["listed"] += 1
            elif mint in BASE_ASSET_MINTS:
                counts["skipped"] += 1
                continue
            else:
                pool = top_pools.get(mint) or await _scheduled_top_pool(client, mint)
                if pool is None:
                    counts["skipped"] += 1
                    continue
                days = await fetch_pool_days(client, pool, now, scheduled=True)
                await store_days(session, mint, BaselineSource.onchain_top_pool, pool, days, now)
                counts["unlisted"] += 1
            await session.commit()
        except (UpstreamUnavailable, UpstreamBadRequest) as exc:
            await session.rollback()
            counts["failed"] += 1
            log.warning("baseline_token_failed", mint=mint, error=type(exc).__name__)
    log.info("baselines_refreshed", **counts)
    return counts
