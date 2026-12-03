import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class TokenTracking(enum.StrEnum):
    core = "core"
    watch = "watch"
    none = "none"


class Token(Base):
    __tablename__ = "tokens"
    __table_args__ = (
        Index(
            "ix_tokens_symbol_trgm",
            "symbol",
            postgresql_using="gin",
            postgresql_ops={"symbol": "gin_trgm_ops"},
        ),
        Index(
            "ix_tokens_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
    )

    mint: Mapped[str] = mapped_column(String(44), primary_key=True)
    coingecko_id: Mapped[str | None] = mapped_column(String, unique=True, nullable=True)
    symbol: Mapped[str] = mapped_column(String, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    image_url: Mapped[str | None] = mapped_column(String, nullable=True)
    tracking: Mapped[TokenTracking] = mapped_column(
        Enum(TokenTracking, name="token_tracking"),
        nullable=False,
        default=TokenTracking.none,
        server_default=TokenTracking.none.value,
    )
    market_cap_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # CoinGecko category membership, set daily for tracked tokens; None = not known.
    is_stablecoin: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_yield_stable: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # Tokenized treasuries, money-market funds and credit: stable value, not a stablecoin.
    is_stable_value: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
