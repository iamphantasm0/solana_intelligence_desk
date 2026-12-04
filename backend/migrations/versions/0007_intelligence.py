"""trade_events, observations and liquidity_snapshots

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "trade_events",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("mint", sa.Text(), nullable=False),
        sa.Column("pool_address", sa.Text(), nullable=True),
        sa.Column("wallet", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("token_amount", sa.Numeric(), nullable=False),
        sa.Column("volume_usd", sa.Numeric(), nullable=False),
        sa.Column("block_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tx_hash", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column(
            "ingested_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trade_events")),
    )
    op.create_index("ix_trade_events_mint_block_time", "trade_events", ["mint", "block_time"])
    op.create_index("ix_trade_events_wallet_block_time", "trade_events", ["wallet", "block_time"])
    op.create_table(
        "observations",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("subject_type", sa.Text(), nullable=False),
        sa.Column("subject_id", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("value", sa.Numeric(), nullable=True),
        sa.Column("window", sa.Text(), nullable=True),
        sa.Column(
            "observed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("methodology_version", sa.Text(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column(
            "evidence",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_observations")),
    )
    op.create_index(
        "ix_observations_subject_observed_at",
        "observations",
        ["subject_type", "subject_id", "observed_at"],
    )
    op.create_table(
        "liquidity_snapshots",
        sa.Column("mint", sa.Text(), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reserve_usd", sa.Numeric(), nullable=False),
        sa.Column("top_pool_reserve_usd", sa.Numeric(), nullable=False),
        sa.PrimaryKeyConstraint("mint", "captured_at", name=op.f("pk_liquidity_snapshots")),
    )


def downgrade() -> None:
    op.drop_table("liquidity_snapshots")
    op.drop_index("ix_observations_subject_observed_at", table_name="observations")
    op.drop_table("observations")
    op.drop_index("ix_trade_events_wallet_block_time", table_name="trade_events")
    op.drop_index("ix_trade_events_mint_block_time", table_name="trade_events")
    op.drop_table("trade_events")
