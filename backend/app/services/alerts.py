"""Watchlist alerts. Derived only from data the scheduled jobs already store: the tracked
rows' ``volume_vs_median`` and the ``liquidity_snapshots`` table. No upstream calls.

Two rules, each written as an append-only observation and deduplicated per (mint, kind):
``alert.volume_surge`` when ``volume_vs_median >= 1.0`` (2× the usual day) and
``alert.liquidity_drop`` when the
total pool liquidity CoinGecko reports is down 20% or more against the snapshot nearest to 24
hours ago (only snapshots 20 to 28 hours old count; with none there is no claim)."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import structlog
from pydantic import BaseModel
from redis.asyncio import Redis
from sqlalchemy import delete, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.insights.rules import ALERT_VOLUME_SURGE_VVM
from app.intelligence.observations import record_observation
from app.models import LiquiditySnapshot, Observation, Token, TokenTracking, WatchlistItem
from app.services.indicators import attach_indicators
from app.services.tracked import read_tracked

log = structlog.get_logger(__name__)

KIND_VOLUME_SURGE = "alert.volume_surge"
KIND_LIQUIDITY_DROP = "alert.liquidity_drop"
ALERT_KINDS = (KIND_VOLUME_SURGE, KIND_LIQUIDITY_DROP)

VOLUME_SURGE_MIN = ALERT_VOLUME_SURGE_VVM  # stored volume_vs_median = volume / median day - 1
LIQUIDITY_DROP_MIN_PCT = Decimal("20")
DEDUP_WINDOW = timedelta(hours=6)
COMPARE_MIN_AGE = timedelta(hours=20)
COMPARE_MAX_AGE = timedelta(hours=28)
COMPARE_TARGET_AGE = timedelta(hours=24)
CURRENT_MAX_AGE = timedelta(hours=2)  # the newest snapshot must be recent to say "now"
ALERT_WINDOW = timedelta(days=7)
RECENT_ALERTS_LIMIT = 200  # newest rows kept; bounds the response for a large watchlist
SNAPSHOT_RETENTION = timedelta(days=8)  # alerts compare against ~24h; the rest is derived data
PRUNE_BATCH = 5000
PRUNE_MAX_BATCHES = 200
SOURCE = "coingecko"


def volume_surge_hit(volume_vs_median: float | None) -> bool:
    return volume_vs_median is not None and volume_vs_median >= VOLUME_SURGE_MIN


def liquidity_drop_pct(current: Decimal, earlier: Decimal) -> Decimal | None:
    """The percentage fall from ``earlier`` to ``current`` when it reaches the threshold."""
    if earlier <= 0:
        return None
    drop = (earlier - current) / earlier * 100
    return drop if drop >= LIQUIDITY_DROP_MIN_PCT else None


def pick_comparison(
    snapshots: Sequence[tuple[datetime, Decimal]], now: datetime
) -> tuple[datetime, Decimal] | None:
    """The snapshot whose age is closest to 24 h, restricted to ages of 20 to 28 h."""
    inside = [s for s in snapshots if COMPARE_MIN_AGE <= now - s[0] <= COMPARE_MAX_AGE]
    if not inside:
        return None
    return min(inside, key=lambda s: abs((now - s[0]) - COMPARE_TARGET_AGE))


def _num(evidence: dict[str, Any], key: str) -> float | None:
    v = evidence.get(key)
    return float(v) if isinstance(v, int | float) and not isinstance(v, bool) else None


def alert_sentence(kind: str, evidence: dict[str, Any], observed_at: datetime) -> str:
    """The factual sentence for an alert. States numbers only: no verdicts, no advice."""
    if kind == KIND_VOLUME_SURGE:
        multiple = _num(evidence, "multiple")
        at = observed_at.astimezone(UTC).strftime("%H:%M")
        if multiple is None:
            return f"Trading volume was well above its usual daily level ({at} UTC)."
        return f"Trading volume reached {multiple:.1f}× its usual daily level ({at} UTC)."
    if kind == KIND_LIQUIDITY_DROP:
        drop = _num(evidence, "drop_pct")
        if drop is None:
            return (
                "Total pool liquidity reported by CoinGecko fell compared with about "
                "24 hours earlier."
            )
        return (
            f"Total pool liquidity reported by CoinGecko fell {round(drop)}% "
            "compared with about 24 hours earlier."
        )
    return "A change was recorded for this token."


async def _recently_alerted(session: AsyncSession, mint: str, kind: str, now: datetime) -> bool:
    latest = await session.scalar(
        select(Observation.observed_at)
        .where(
            Observation.subject_type == "token",
            Observation.subject_id == mint,
            Observation.kind == kind,
        )
        .order_by(Observation.observed_at.desc())
        .limit(1)
    )
    return latest is not None and now - latest < DEDUP_WINDOW


async def _snapshots(
    session: AsyncSession, mint: str, now: datetime
) -> list[tuple[datetime, Decimal]]:
    rows = await session.execute(
        select(LiquiditySnapshot.captured_at, LiquiditySnapshot.reserve_usd)
        .where(
            LiquiditySnapshot.mint == mint,
            LiquiditySnapshot.captured_at >= now - COMPARE_MAX_AGE,
            LiquiditySnapshot.reserve_usd.is_not(None),  # NOT NULL in the schema; skip defensively
        )
        .order_by(LiquiditySnapshot.captured_at.desc())
    )
    return [(at, Decimal(reserve)) for at, reserve in rows]


async def _evaluate_mint(session: AsyncSession, mint: str, vvm: float | None, now: datetime) -> int:
    written = 0
    if volume_surge_hit(vvm) and not await _recently_alerted(session, mint, KIND_VOLUME_SURGE, now):
        assert vvm is not None
        await record_observation(
            session,
            subject_type="token",
            subject_id=mint,
            kind=KIND_VOLUME_SURGE,
            value=Decimal(str(vvm)),
            window="24h",
            source=SOURCE,
            evidence={
                "volume_vs_median": vvm,
                "multiple": vvm + 1.0,
                "threshold": VOLUME_SURGE_MIN,
                "evaluated_at": now.isoformat(),
            },
        )
        written += 1
    snaps = await _snapshots(session, mint, now)
    if snaps and now - snaps[0][0] <= CURRENT_MAX_AGE:
        current_at, current = snaps[0]
        earlier = pick_comparison(snaps, now)
        drop = liquidity_drop_pct(current, earlier[1]) if earlier else None
        if (
            earlier is not None
            and drop is not None
            and not await _recently_alerted(session, mint, KIND_LIQUIDITY_DROP, now)
        ):
            await record_observation(
                session,
                subject_type="token",
                subject_id=mint,
                kind=KIND_LIQUIDITY_DROP,
                value=drop,
                window="24h",
                source=SOURCE,
                evidence={
                    "drop_pct": float(drop),
                    "current_reserve_usd": float(current),
                    "earlier_reserve_usd": float(earlier[1]),
                    "snapshot_at": current_at.isoformat(),
                    "earlier_snapshot_at": earlier[0].isoformat(),
                    "threshold_pct": float(LIQUIDITY_DROP_MIN_PCT),
                    "field": "reserve_usd",
                },
            )
            written += 1
    return written


async def prune_liquidity_snapshots(
    session: AsyncSession, now: datetime | None = None, batch_size: int = PRUNE_BATCH
) -> int:
    """Delete derived liquidity snapshots older than the retention window, in committed batches so
    one run never holds a long lock. Returns the rows deleted. A data-retention delete: alerts only
    read the last ~28 hours."""
    cutoff = (now or datetime.now(UTC)) - SNAPSHOT_RETENTION
    total = 0
    for _ in range(PRUNE_MAX_BATCHES):
        old = (
            select(LiquiditySnapshot.mint, LiquiditySnapshot.captured_at)
            .where(LiquiditySnapshot.captured_at < cutoff)
            .limit(batch_size)
        )
        result = await session.execute(
            delete(LiquiditySnapshot).where(
                tuple_(LiquiditySnapshot.mint, LiquiditySnapshot.captured_at).in_(old)
            )
        )
        n = int(result.rowcount or 0)  # type: ignore[attr-defined]
        await session.commit()
        total += n
        if n < batch_size:
            break
    if total:
        log.info("liquidity_snapshots_pruned", deleted=total)
    return total


async def evaluate_alerts(session: AsyncSession, redis: Redis, now: datetime | None = None) -> int:
    """Evaluate the watchlist, then prune old liquidity snapshots (which also runs with an empty
    watchlist). Returns observations written."""
    now = now or datetime.now(UTC)
    try:
        return await _evaluate(session, redis, now)
    finally:
        try:
            await prune_liquidity_snapshots(session, now)
        except Exception as exc:  # retention must never fail the alert job
            await session.rollback()
            log.error("snapshot_prune_failed", error=type(exc).__name__)


async def _evaluate(session: AsyncSession, redis: Redis, now: datetime) -> int:
    """Evaluate every watchlisted mint that has a tracked row. Returns observations written.
    Mints with no tracked row or no usable snapshot are skipped silently; an error on one mint
    is logged and does not stop the others."""
    watched = set((await session.execute(select(WatchlistItem.mint).distinct())).scalars())
    if not watched:
        return 0
    tokens = list(
        (
            await session.execute(
                select(Token).where(
                    Token.mint.in_(watched),
                    Token.tracking.in_([TokenTracking.core, TokenTracking.watch]),
                )
            )
        ).scalars()
    )
    vvm_by_mint: dict[str, float | None] = {}
    for set_name, tracking in (("core", TokenTracking.core), ("watch", TokenTracking.watch)):
        subset = [t for t in tokens if t.tracking == tracking]
        if not subset:
            continue
        rows = await read_tracked(redis, set_name, subset, now)  # type: ignore[arg-type]
        await attach_indicators(session, rows, now)
        for row in rows:
            metric = row.indicators.get("volume_vs_median")
            vvm_by_mint[row.mint] = metric.value if metric is not None else None
    written = 0
    for t in tokens:
        try:
            async with session.begin_nested():
                written += await _evaluate_mint(session, t.mint, vvm_by_mint.get(t.mint), now)
        except Exception as exc:  # one bad mint must not stop the job
            log.error("alert_mint_failed", mint=t.mint, error=type(exc).__name__)
    await session.commit()
    log.info("alerts_evaluated", mints=len(tokens), written=written)
    return written


class AlertView(BaseModel):
    id: int
    kind: str
    mint: str
    symbol: str | None = None
    name: str | None = None
    observed_at: datetime
    sentence: str
    evidence: dict[str, Any]


async def recent_alerts(
    session: AsyncSession, mints: Sequence[str], now: datetime | None = None
) -> list[AlertView]:
    """Alert observations for ``mints`` from the last 7 days, newest first."""
    if not mints:
        return []
    now = now or datetime.now(UTC)
    rows = await session.execute(
        select(Observation, Token.symbol, Token.name)
        .outerjoin(Token, Token.mint == Observation.subject_id)
        .where(
            Observation.subject_type == "token",
            Observation.subject_id.in_(mints),
            Observation.kind.in_(ALERT_KINDS),
            Observation.observed_at >= now - ALERT_WINDOW,
        )
        .order_by(Observation.observed_at.desc(), Observation.id.desc())
        .limit(RECENT_ALERTS_LIMIT)
    )
    return [
        AlertView(
            id=o.id,
            kind=o.kind,
            mint=o.subject_id,
            symbol=symbol,
            name=name,
            observed_at=o.observed_at,
            sentence=alert_sentence(o.kind, o.evidence, o.observed_at),
            evidence=o.evidence,
        )
        for o, symbol, name in rows
    ]
