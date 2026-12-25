"""piggy banks: how much is already saved for the next time a planned expense happens

Revision ID: 0074
Revises: 0073
Create Date: 2026-12-25 15:00:00

`saved_for` is the month the amount belongs to: once that month is over, it no longer counts.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0074"
down_revision: str | None = "0073"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "finance_forecasts",
        sa.Column("saved_amount", sa.Numeric(20, 2), server_default=sa.text("0"), nullable=False),
    )
    op.add_column("finance_forecasts", sa.Column("saved_for", sa.Date(), nullable=True))
    op.create_check_constraint(
        op.f("ck_finance_forecasts__saved_not_negative"), "finance_forecasts", "saved_amount >= 0"
    )
    op.create_check_constraint(
        op.f("ck_finance_forecasts__saved_for_first_day"),
        "finance_forecasts",
        "saved_for IS NULL OR EXTRACT(DAY FROM saved_for) = 1",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_finance_forecasts__saved_for_first_day"), "finance_forecasts", type_="check"
    )
    op.drop_constraint(
        op.f("ck_finance_forecasts__saved_not_negative"), "finance_forecasts", type_="check"
    )
    op.drop_column("finance_forecasts", "saved_for")
    op.drop_column("finance_forecasts", "saved_amount")
