from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, DateTime, Identity, Index, Numeric, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Observation(Base):
    """An append-only measurement about a subject. There is deliberately no update path."""

    __tablename__ = "observations"
    __table_args__ = (
        Index("ix_observations_subject_observed_at", "subject_type", "subject_id", "observed_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    subject_type: Mapped[str] = mapped_column(Text, nullable=False)
    subject_id: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[Decimal | None] = mapped_column(Numeric)
    window: Mapped[str | None] = mapped_column(Text)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    methodology_version: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default="{}")


class LiquiditySnapshot(Base):
    """Token-level liquidity at a point in time (feeds the liquidity trend)."""

    __tablename__ = "liquidity_snapshots"

    mint: Mapped[str] = mapped_column(Text, primary_key=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    reserve_usd: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    top_pool_reserve_usd: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
