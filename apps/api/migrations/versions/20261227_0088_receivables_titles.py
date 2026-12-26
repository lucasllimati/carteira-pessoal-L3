"""receivables with a reminder, purchases paid from savings and a title of one's own

Revision ID: 0088
Revises: 0087
Create Date: 2026-12-27 01:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0088"
down_revision: str | None = "0087"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TARGET = ["finance_transactions.user_id", "finance_transactions.id"]


def _stamps() -> list[sa.Column[object]]:
    now = sa.text("now()")
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=now, nullable=False)
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    op.add_column("finance_transactions", sa.Column("title", sa.LargeBinary(), nullable=True))
    op.create_table(
        "finance_receivables",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("expense_id", sa.Uuid(), nullable=True),
        sa.Column("who", sa.LargeBinary(), nullable=False),
        sa.Column("note", sa.LargeBinary(), nullable=True),
        sa.Column("amount", sa.Numeric(20, 2), nullable=True),
        sa.Column("remind_on", sa.Date(), nullable=False),
        sa.Column("monthly", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("settled_on", sa.Date(), nullable=True),
        *_stamps(),
        sa.CheckConstraint(
            "(expense_id IS NULL AND amount IS NOT NULL AND amount > 0)"
            " OR (expense_id IS NOT NULL AND amount IS NULL AND NOT monthly"
            " AND settled_on IS NULL)",
            name=op.f("ck_finance_receivables__amount_or_expense"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_receivables")),
        sa.UniqueConstraint("expense_id", name=op.f("uq_finance_receivables__expense_id")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_receivables__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "expense_id"],
            _TARGET,
            name=op.f("fk_finance_receivables__user_id_expense_id__finance_transactions"),
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        op.f("ix_finance_receivables__user_id_expense_id"),
        "finance_receivables",
        ["user_id", "expense_id"],
    )
    op.create_table(
        "finance_box_uses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("withdrawal_id", sa.Uuid(), nullable=False),
        sa.Column("expense_id", sa.Uuid(), nullable=False),
        *_stamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_box_uses")),
        sa.UniqueConstraint("expense_id", name=op.f("uq_finance_box_uses__expense_id")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_box_uses__user_id__users"),
            ondelete="CASCADE",
        ),
        *(
            sa.ForeignKeyConstraint(
                ["user_id", column],
                _TARGET,
                name=op.f(f"fk_finance_box_uses__user_id_{column}__finance_transactions"),
                ondelete="CASCADE",
            )
            for column in ("withdrawal_id", "expense_id")
        ),
    )
    for column in ("withdrawal_id", "expense_id"):
        op.create_index(
            op.f(f"ix_finance_box_uses__user_id_{column}"), "finance_box_uses", ["user_id", column]
        )


def downgrade() -> None:
    op.drop_table("finance_box_uses")
    op.drop_table("finance_receivables")
    op.drop_column("finance_transactions", "title")
