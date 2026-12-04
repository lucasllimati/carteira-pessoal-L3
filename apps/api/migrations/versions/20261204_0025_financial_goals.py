"""financial goals (net worth and passive income)

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-04 15:00:00

One saved goal per person and kind, in reais, with an optional target month (day 1).
Downgrade drops the table.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "financial_goals",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("target", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("target_month", sa.Date(), nullable=True),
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
        sa.CheckConstraint(
            "kind IN ('net_worth', 'passive_income')",
            name=op.f("ck_financial_goals__kind_valid"),
        ),
        sa.CheckConstraint("target > 0", name=op.f("ck_financial_goals__target_positive")),
        sa.CheckConstraint(
            "target_month IS NULL OR EXTRACT(DAY FROM target_month) = 1",
            name=op.f("ck_financial_goals__target_month_first_day"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_financial_goals__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "kind", name=op.f("pk_financial_goals")),
    )


def downgrade() -> None:
    op.drop_table("financial_goals")
