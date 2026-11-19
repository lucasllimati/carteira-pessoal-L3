"""create index rates (CDI daily, global reference)

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-19 09:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "index_rates",
        sa.Column("series", sa.String(length=16), nullable=False),
        sa.Column("rate_date", sa.Date(), nullable=False),
        sa.Column("rate", sa.Numeric(precision=12, scale=8), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("series IN ('cdi')", name=op.f("ck_index_rates__series_valid")),
        sa.CheckConstraint("rate >= 0 AND rate < 1", name=op.f("ck_index_rates__rate_range")),
        sa.PrimaryKeyConstraint("series", "rate_date", name=op.f("pk_index_rates")),
    )


def downgrade() -> None:
    op.drop_table("index_rates")
