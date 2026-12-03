"""tokens.is_stablecoin and tokens.is_yield_stable (CoinGecko category flags)

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Nullable: None means "not known yet" (the price-behaviour fallback rule applies).
    op.add_column("tokens", sa.Column("is_stablecoin", sa.Boolean(), nullable=True))
    op.add_column("tokens", sa.Column("is_yield_stable", sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column("tokens", "is_yield_stable")
    op.drop_column("tokens", "is_stablecoin")
