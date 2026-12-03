"""tokens table with trigram indexes

Revision ID: 0001
Revises:
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

token_tracking = postgresql.ENUM("core", "watch", "none", name="token_tracking", create_type=False)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    token_tracking.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "tokens",
        sa.Column("mint", sa.String(length=44), nullable=False),
        sa.Column("coingecko_id", sa.String(), nullable=True),
        sa.Column("symbol", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("image_url", sa.String(), nullable=True),
        sa.Column("tracking", token_tracking, server_default="none", nullable=False),
        sa.Column("market_cap_rank", sa.Integer(), nullable=True),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("mint", name=op.f("pk_tokens")),
        sa.UniqueConstraint("coingecko_id", name=op.f("uq_tokens_coingecko_id")),
    )
    op.create_index(
        "ix_tokens_symbol_trgm",
        "tokens",
        ["symbol"],
        postgresql_using="gin",
        postgresql_ops={"symbol": "gin_trgm_ops"},
    )
    op.create_index(
        "ix_tokens_name_trgm",
        "tokens",
        ["name"],
        postgresql_using="gin",
        postgresql_ops={"name": "gin_trgm_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_tokens_name_trgm", table_name="tokens")
    op.drop_index("ix_tokens_symbol_trgm", table_name="tokens")
    op.drop_table("tokens")
    token_tracking.drop(op.get_bind(), checkfirst=True)
    # The pg_trgm extension is intentionally left in place.
