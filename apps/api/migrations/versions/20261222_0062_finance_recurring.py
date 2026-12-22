"""recurring entries (AUVP): the model that repeats and what was done with each month

Revision ID: 0062
Revises: 0061
Create Date: 2026-12-22 10:00:00

`finance_recurring` is the model the person creates (account, category, signed amount,
encrypted description, day of the month, every N months, start and optional end).
`finance_recurring_months` records what was done with one month of a model: posted (it
became a transaction) or skipped. No row = still open. Deleting the posted transaction
reopens the month; deleting the account, the model or the person deletes the rows.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0062"
down_revision: str | None = "0061"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _stamps() -> list[sa.Column[object]]:
    return [
        sa.Column(
            name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        )
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    op.create_table(
        "finance_recurring",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=True),
        sa.Column("description", sa.LargeBinary(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("day_of_month", sa.SmallInteger(), nullable=False),
        sa.Column("every_months", sa.SmallInteger(), nullable=False),
        sa.Column("start_month", sa.Date(), nullable=False),
        sa.Column("end_month", sa.Date(), nullable=True),
        *_stamps(),
        sa.CheckConstraint("amount <> 0", name=op.f("ck_finance_recurring__amount_not_zero")),
        sa.CheckConstraint(
            "day_of_month BETWEEN 1 AND 31",
            name=op.f("ck_finance_recurring__day_of_month_range"),
        ),
        sa.CheckConstraint(
            "every_months BETWEEN 1 AND 60",
            name=op.f("ck_finance_recurring__every_months_range"),
        ),
        sa.CheckConstraint(
            "EXTRACT(DAY FROM start_month) = 1",
            name=op.f("ck_finance_recurring__start_month_first_day"),
        ),
        sa.CheckConstraint(
            "end_month IS NULL OR "
            "(EXTRACT(DAY FROM end_month) = 1 AND end_month >= start_month)",
            name=op.f("ck_finance_recurring__end_month_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_recurring__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "account_id"],
            ["finance_accounts.user_id", "finance_accounts.id"],
            name=op.f("fk_finance_recurring__user_id__finance_accounts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["finance_categories.user_id", "finance_categories.id"],
            name=op.f("fk_finance_recurring__user_id__finance_categories"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_recurring")),
        sa.UniqueConstraint("user_id", "id", name=op.f("uq_finance_recurring__user_id_id")),
    )
    op.create_index(op.f("ix_finance_recurring__user_id"), "finance_recurring", ["user_id"])
    op.create_table(
        "finance_recurring_months",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("recurring_id", sa.Uuid(), nullable=False),
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=7), nullable=False),
        sa.Column("transaction_id", sa.Uuid(), nullable=True),
        *_stamps(),
        sa.CheckConstraint(
            "EXTRACT(DAY FROM month) = 1",
            name=op.f("ck_finance_recurring_months__month_first_day"),
        ),
        sa.CheckConstraint(
            "status IN ('posted', 'skipped')",
            name=op.f("ck_finance_recurring_months__status_valid"),
        ),
        sa.CheckConstraint(
            "(status = 'posted') = (transaction_id IS NOT NULL)",
            name=op.f("ck_finance_recurring_months__status_matches_transaction"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_recurring_months__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "recurring_id"],
            ["finance_recurring.user_id", "finance_recurring.id"],
            name=op.f("fk_finance_recurring_months__user_id__finance_recurring"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "transaction_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            name=op.f("fk_finance_recurring_months__user_id__finance_transactions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_recurring_months")),
        sa.UniqueConstraint(
            "user_id",
            "recurring_id",
            "month",
            name=op.f("uq_finance_recurring_months__user_id_recurring_id_month"),
        ),
    )
    op.create_index(
        op.f("ix_finance_recurring_months__user_id_month"),
        "finance_recurring_months",
        ["user_id", "month"],
    )
    op.create_index(
        op.f("ix_finance_recurring_months__transaction_id"),
        "finance_recurring_months",
        ["transaction_id"],
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_finance_recurring_months__user_id_month"),
        table_name="finance_recurring_months",
    )
    op.drop_table("finance_recurring_months")
    op.drop_index(op.f("ix_finance_recurring__user_id"), table_name="finance_recurring")
    op.drop_table("finance_recurring")
