"""balances checked against the bank and closed months

Revision ID: 0089
Revises: 0088
Create Date: 2026-12-27 03:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0089"
down_revision: str | None = "0088"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _stamps() -> list[sa.Column[object]]:
    now = sa.text("now()")
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=now, nullable=False)
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    op.create_table(
        "finance_balance_checks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("checked_on", sa.Date(), nullable=False),
        sa.Column("balance", sa.Numeric(20, 2), nullable=False),
        *_stamps(),
        sa.CheckConstraint(
            "EXTRACT(DAY FROM month) = 1", name=op.f("ck_finance_balance_checks__month_first_day")
        ),
        sa.CheckConstraint(
            "checked_on >= month AND checked_on < month + interval '1 month'",
            name=op.f("ck_finance_balance_checks__checked_in_month"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_balance_checks")),
        sa.UniqueConstraint(
            "account_id", "month", name=op.f("uq_finance_balance_checks__account_id_month")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_balance_checks__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "account_id"],
            ["finance_accounts.user_id", "finance_accounts.id"],
            name=op.f("fk_finance_balance_checks__user_id_account_id__finance_accounts"),
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        op.f("ix_finance_balance_checks__user_id_month"),
        "finance_balance_checks",
        ["user_id", "month"],
    )
    op.create_table(
        "finance_closed_months",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("month", sa.Date(), nullable=False),
        *_stamps(),
        sa.CheckConstraint(
            "EXTRACT(DAY FROM month) = 1", name=op.f("ck_finance_closed_months__month_first_day")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_closed_months")),
        sa.UniqueConstraint(
            "user_id", "month", name=op.f("uq_finance_closed_months__user_id_month")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_closed_months__user_id__users"),
            ondelete="CASCADE",
        ),
    )


def downgrade() -> None:
    op.drop_table("finance_closed_months")
    op.drop_table("finance_balance_checks")
