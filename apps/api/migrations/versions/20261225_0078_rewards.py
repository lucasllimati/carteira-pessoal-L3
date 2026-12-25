"""rewards: cashback, points and miles, typed by the person

Revision ID: 0078
Revises: 0077
Create Date: 2026-12-25 20:00:00

The name of the program is encrypted, like the forecasts and the loans.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0078"
down_revision: str | None = "0077"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "finance_rewards",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.LargeBinary(), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("balance", sa.Numeric(20, 2), nullable=False),
        sa.Column("expiring", sa.Numeric(20, 2), nullable=True),
        sa.Column("expires_on", sa.Date(), nullable=True),
        sa.Column("result_year", sa.SmallInteger(), nullable=True),
        sa.Column("returned", sa.Numeric(20, 2), nullable=True),
        sa.Column("fee", sa.Numeric(20, 2), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "kind IN ('points', 'miles', 'cashback')", name=op.f("ck_finance_rewards__kind_valid")
        ),
        sa.CheckConstraint("balance >= 0", name=op.f("ck_finance_rewards__balance_not_negative")),
        sa.CheckConstraint(
            "(expiring IS NULL) = (expires_on IS NULL)"
            " AND (expiring IS NULL OR (expiring > 0 AND expiring <= balance))",
            name=op.f("ck_finance_rewards__expiring_with_date"),
        ),
        sa.CheckConstraint(
            "(result_year IS NULL) = (returned IS NULL) AND (returned IS NULL) = (fee IS NULL)"
            " AND (returned IS NULL OR (returned >= 0 AND fee >= 0))",
            name=op.f("ck_finance_rewards__result_complete"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_rewards__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_rewards")),
    )
    op.create_index(op.f("ix_finance_rewards__user_id"), "finance_rewards", ["user_id"])


def downgrade() -> None:
    op.drop_table("finance_rewards")
