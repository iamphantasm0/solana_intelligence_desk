import enum
from datetime import date, datetime

from sqlalchemy import Date, DateTime, Enum, Float, ForeignKey, PrimaryKeyConstraint, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class BaselineSource(enum.StrEnum):
    coingecko_aggregate = "coingecko_aggregate"
    onchain_top_pool = "onchain_top_pool"


class VolumeBaseline(Base):
    """One complete UTC day of volume per (token, source). Sources are never mixed."""

    __tablename__ = "volume_baselines"
    __table_args__ = (PrimaryKeyConstraint("mint", "source", "day", name="pk_volume_baselines"),)

    mint: Mapped[str] = mapped_column(
        String(44), ForeignKey("tokens.mint", ondelete="CASCADE"), nullable=False
    )
    source: Mapped[BaselineSource] = mapped_column(
        Enum(BaselineSource, name="baseline_source"), nullable=False
    )
    day: Mapped[date] = mapped_column(Date, nullable=False)
    volume_usd: Mapped[float] = mapped_column(Float, nullable=False)
    pool_address: Mapped[str | None] = mapped_column(String, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
