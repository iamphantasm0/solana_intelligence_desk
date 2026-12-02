"""volume_baselines table (daily volume per token and source)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

baseline_source = postgresql.ENUM(
    "coingecko_aggregate", "onchain_top_pool", name="baseline_source", create_type=False
)


def upgrade() -> None:
    baseline_source.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "volume_baselines",
        sa.Column("mint", sa.String(length=44), nullable=False),
        sa.Column("source", baseline_source, nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("volume_usd", sa.Float(), nullable=False),
        sa.Column("pool_address", sa.String(), nullable=True),
        sa.Column(
            "fetched_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["mint"],
            ["tokens.mint"],
            name=op.f("fk_volume_baselines_mint_tokens"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("mint", "source", "day", name=op.f("pk_volume_baselines")),
    )


def downgrade() -> None:
    op.drop_table("volume_baselines")
    baseline_source.drop(op.get_bind(), checkfirst=True)
