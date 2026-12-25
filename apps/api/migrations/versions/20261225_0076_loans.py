"""loans: debts and financing contracts, paid by the SAC or the Price table (ADR 0034)

Revision ID: 0076
Revises: 0074
Create Date: 2026-12-25 16:00:00

Number 0075 belongs to another change in progress. The name is encrypted, like the forecasts.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0076"
down_revision: str | None = "0074"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "finance_loans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.LargeBinary(), nullable=False),
        sa.Column("method", sa.String(length=10), nullable=False),
        sa.Column("amount", sa.Numeric(20, 2), nullable=False),
        sa.Column("rate_pct", sa.Numeric(10, 6), nullable=False),
        sa.Column("rate_period", sa.String(length=10), nullable=False),
        sa.Column("months", sa.SmallInteger(), nullable=False),
        sa.Column("first_due", sa.Date(), nullable=False),
        sa.Column("balance", sa.Numeric(20, 2), nullable=True),
        sa.Column("balance_on", sa.Date(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("method IN ('price', 'sac')", name=op.f("ck_finance_loans__method_valid")),
        sa.CheckConstraint(
            "rate_period IN ('month', 'year')", name=op.f("ck_finance_loans__rate_period_valid")
        ),
        sa.CheckConstraint("amount > 0", name=op.f("ck_finance_loans__amount_positive")),
        sa.CheckConstraint(
            "rate_pct BETWEEN 0 AND 1000", name=op.f("ck_finance_loans__rate_pct_range")
        ),
        sa.CheckConstraint("months BETWEEN 1 AND 480", name=op.f("ck_finance_loans__months_range")),
        sa.CheckConstraint(
            "(balance IS NULL) = (balance_on IS NULL) AND (balance IS NULL OR balance > 0)",
            name=op.f("ck_finance_loans__balance_with_date"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_loans__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_loans")),
    )
    op.create_index(op.f("ix_finance_loans__user_id"), "finance_loans", ["user_id"])


def downgrade() -> None:
    op.drop_table("finance_loans")
