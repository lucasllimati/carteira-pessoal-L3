"""finance budgets per category

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-01 14:00:00

Finanças F3 (plano 2026-11-23): budget per expense category in reais, a monthly default
(`month` NULL) or the exception of one month (`month` on day 1). Deleting the category
deletes its budgets. Downgrade drops the table.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "finance_budgets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("month", sa.Date(), nullable=True),
        sa.Column("amount", sa.Numeric(precision=20, scale=2), nullable=False),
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
        sa.CheckConstraint("amount > 0", name=op.f("ck_finance_budgets__amount_positive")),
        sa.CheckConstraint(
            "month IS NULL OR EXTRACT(DAY FROM month) = 1",
            name=op.f("ck_finance_budgets__month_first_day"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["finance_categories.user_id", "finance_categories.id"],
            name=op.f("fk_finance_budgets__user_id_finance_categories"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_budgets__user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_budgets")),
    )
    op.create_index(op.f("ix_finance_budgets__user_id"), "finance_budgets", ["user_id"])
    op.create_index(
        "uq_finance_budgets__user_id_category_id_default",
        "finance_budgets",
        ["user_id", "category_id"],
        unique=True,
        postgresql_where=sa.text("month IS NULL"),
    )
    op.create_index(
        "uq_finance_budgets__user_id_category_id_month",
        "finance_budgets",
        ["user_id", "category_id", "month"],
        unique=True,
        postgresql_where=sa.text("month IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_finance_budgets__user_id_category_id_month", table_name="finance_budgets")
    op.drop_index("uq_finance_budgets__user_id_category_id_default", table_name="finance_budgets")
    op.drop_index(op.f("ix_finance_budgets__user_id"), table_name="finance_budgets")
    op.drop_table("finance_budgets")
