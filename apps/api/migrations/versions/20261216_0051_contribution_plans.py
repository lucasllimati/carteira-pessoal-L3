"""contribution plans

Revision ID: 0051
Revises: 0050
Create Date: 2026-12-16 15:00:00

How much the person wants to invest per month in a portfolio, one row per change of plan:
each row is valid from its month on, so past months keep what had been agreed.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0051"
down_revision: str | None = "0050"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "contribution_plans",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("portfolio_id", sa.Uuid(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("start_month", sa.Date(), nullable=False),
        sa.Column("monthly_amount", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "currency IN ('BRL', 'USD')", name=op.f("ck_contribution_plans__currency_valid")
        ),
        sa.CheckConstraint(
            "monthly_amount >= 0",
            name=op.f("ck_contribution_plans__monthly_amount_not_negative"),
        ),
        sa.CheckConstraint(
            "EXTRACT(DAY FROM start_month) = 1",
            name=op.f("ck_contribution_plans__start_month_first_day"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_contribution_plans__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "portfolio_id"],
            ["portfolios.user_id", "portfolios.id"],
            name=op.f("fk_contribution_plans__user_id_portfolio_id__portfolios"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "portfolio_id", "currency", "start_month", name=op.f("pk_contribution_plans")
        ),
    )
    op.create_index(
        op.f("ix_contribution_plans__user_id_portfolio_id"),
        "contribution_plans",
        ["user_id", "portfolio_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_contribution_plans__user_id_portfolio_id"), table_name="contribution_plans"
    )
    op.drop_table("contribution_plans")
