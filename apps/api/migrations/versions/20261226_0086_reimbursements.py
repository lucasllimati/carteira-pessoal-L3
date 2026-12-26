"""reimbursements: how much of an incoming entry pays back an expense

Revision ID: 0086
Revises: 0085
Create Date: 2026-12-26 23:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0086"
down_revision: str | None = "0085"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "finance_reimbursements"
_TARGET = ["finance_transactions.user_id", "finance_transactions.id"]


def upgrade() -> None:
    now = sa.text("now()")
    op.create_table(
        _TABLE,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("expense_id", sa.Uuid(), nullable=False),
        sa.Column("income_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(20, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.CheckConstraint("amount > 0", name=op.f("ck_finance_reimbursements__amount_positive")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_reimbursements")),
        sa.UniqueConstraint(
            "expense_id", "income_id", name=op.f("uq_finance_reimbursements__expense_id_income_id")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_reimbursements__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "expense_id"],
            _TARGET,
            name=op.f("fk_finance_reimbursements__user_id_expense_id__finance_transactions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "income_id"],
            _TARGET,
            name=op.f("fk_finance_reimbursements__user_id_income_id__finance_transactions"),
            ondelete="CASCADE",
        ),
    )
    for column in ("expense_id", "income_id"):
        op.create_index(
            op.f(f"ix_finance_reimbursements__user_id_{column}"), _TABLE, ["user_id", column]
        )


def downgrade() -> None:
    op.drop_table(_TABLE)
