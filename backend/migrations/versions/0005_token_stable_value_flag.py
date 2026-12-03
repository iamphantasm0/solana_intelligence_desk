"""tokens.is_stable_value (CoinGecko tokenized treasury, money-market and credit categories)

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Nullable: None means "not known yet" (the behaviour rules apply).
    op.add_column("tokens", sa.Column("is_stable_value", sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.drop_column("tokens", "is_stable_value")
