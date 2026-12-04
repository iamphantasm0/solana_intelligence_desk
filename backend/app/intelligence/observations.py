"""Append-only observations: one measurement about a subject at a point in time."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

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
