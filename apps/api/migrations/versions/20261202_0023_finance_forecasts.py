"""finance forecasts (recurring expected expenses)

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-02 10:00:00

Finanças F3b (plano 2026-11-23): an expected expense in reais, every N months (1 to 60)
from a start month, or once (`every_months` NULL), until an optional end month. The name
is encrypted per user. Deleting the category moves the forecast to the fallback one (the
app does it, like transactions and rules), so the category FK has no cascade. Downgrade
drops the table.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "finance_forecasts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.LargeBinary(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("start_month", sa.Date(), nullable=False),
        sa.Column("every_months", sa.SmallInteger(), nullable=True),
        sa.Column("end_month", sa.Date(), nullable=True),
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
        sa.CheckConstraint("amount > 0", name=op.f("ck_finance_forecasts__amount_positive")),
        sa.CheckConstraint(
            "every_months IS NULL OR every_months BETWEEN 1 AND 60",
            name=op.f("ck_finance_forecasts__every_months_range"),
        ),
        sa.CheckConstraint(
            "EXTRACT(DAY FROM start_month) = 1",
            name=op.f("ck_finance_forecasts__start_month_first_day"),
        ),
        sa.CheckConstraint(
            "end_month IS NULL OR (EXTRACT(DAY FROM end_month) = 1 AND end_month >= start_month)",
            name=op.f("ck_finance_forecasts__end_month_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["finance_categories.user_id", "finance_categories.id"],
            name=op.f("fk_finance_forecasts__user_id__finance_categories"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_forecasts__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_forecasts")),
    )
    op.create_index(op.f("ix_finance_forecasts__user_id"), "finance_forecasts", ["user_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_finance_forecasts__user_id"), table_name="finance_forecasts")
    op.drop_table("finance_forecasts")
