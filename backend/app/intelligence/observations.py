"""Append-only observations: one measurement about a subject at a point in time."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.metrics import METHODOLOGY_VERSION
from app.models.observation import Observation


async def record_observation(
    session: AsyncSession,
    *,
    subject_type: str,
    subject_id: str,
    kind: str,
    value: Decimal | None,
    window: str | None,
    source: str,
    evidence: dict[str, Any] | list[Any],
) -> int:
    """Insert one observation and return its id. There is deliberately no update path."""
    row = Observation(
        subject_type=subject_type,
        subject_id=subject_id,
        kind=kind,
        value=value,
        window=window,
        observed_at=datetime.now(UTC),
        methodology_version=METHODOLOGY_VERSION,
        source=source,
        evidence=evidence,
    )
    session.add(row)
    await session.flush()
    return row.id


async def has_observation_since(
    session: AsyncSession, *, subject_type: str, subject_id: str, kind: str, since: datetime
) -> bool:
    """True when this subject already has an observation of this kind taken at or after
    ``since``. Callers that write on every fetch use it to write once per fetched data."""
    seen = await session.scalar(
        select(Observation.id)
        .where(
            Observation.subject_type == subject_type,
            Observation.subject_id == subject_id,
            Observation.kind == kind,
            Observation.observed_at >= since,
        )
        .limit(1)
    )
    return seen is not None
