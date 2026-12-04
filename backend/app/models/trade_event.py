from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Index, Numeric, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class TradeEvent(Base):
    """One DEX trade, keyed by the CoinGecko trade id so re-ingesting is a no-op."""

    __tablename__ = "trade_events"
    __table_args__ = (
        Index("ix_trade_events_mint_block_time", "mint", "block_time"),
        Index("ix_trade_events_wallet_block_time", "wallet", "block_time"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    mint: Mapped[str] = mapped_column(Text, nullable=False)
    pool_address: Mapped[str | None] = mapped_column(Text)
    wallet: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    token_amount: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    volume_usd: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    block_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    tx_hash: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
