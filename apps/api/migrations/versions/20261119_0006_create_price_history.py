"""create price history and coverage (public daily closes, global reference)

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-19 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "price_history",
        sa.Column("ticker", sa.String(length=12), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("price_date", sa.Date(), nullable=False),
        sa.Column("close", sa.Numeric(precision=20, scale=8), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "currency IN ('BRL', 'USD')", name=op.f("ck_price_history__currency_valid")
        ),
        sa.CheckConstraint("close > 0", name=op.f("ck_price_history__close_positive")),
        sa.PrimaryKeyConstraint(
            "ticker", "currency", "price_date", name=op.f("pk_price_history")
        ),
    )
    op.create_table(
        "price_coverage",
        sa.Column("ticker", sa.String(length=12), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("covered_from", sa.Date(), nullable=False),
        sa.Column("covered_until", sa.Date(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "currency IN ('BRL', 'USD')", name=op.f("ck_price_coverage__currency_valid")
        ),
        sa.CheckConstraint(
            "covered_from <= covered_until", name=op.f("ck_price_coverage__range_valid")
        ),
        sa.PrimaryKeyConstraint("ticker", "currency", name=op.f("pk_price_coverage")),
    )


def downgrade() -> None:
    op.drop_table("price_coverage")
    op.drop_table("price_history")
