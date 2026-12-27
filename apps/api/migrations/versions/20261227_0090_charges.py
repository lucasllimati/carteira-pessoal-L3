"""given up receivables and what the phone notices may say

Revision ID: 0090
Revises: 0089
Create Date: 2026-12-27 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0090"
down_revision: str | None = "0089"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "finance_receivables"
_CHECK = "ck_finance_receivables__amount_or_expense"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("given_up_on", sa.Date(), nullable=True))
    op.drop_constraint(op.f(_CHECK), _TABLE, type_="check")
    op.create_check_constraint(
        op.f(_CHECK),
        _TABLE,
        "(amount IS NULL OR amount > 0) AND NOT (settled_on IS NOT NULL AND given_up_on IS NOT"
        " NULL) AND ((expense_id IS NULL AND amount IS NOT NULL) OR (expense_id IS NOT NULL"
        " AND NOT monthly AND settled_on IS NULL AND (amount IS NULL) = (given_up_on IS NULL)))",
    )
    op.add_column(
        "users",
        sa.Column("notice_details", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column("phone_notices", sa.Column("detail", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    op.drop_column("phone_notices", "detail")
    op.drop_column("users", "notice_details")
    op.drop_constraint(op.f(_CHECK), _TABLE, type_="check")
    op.execute(
        "DELETE FROM finance_receivables WHERE expense_id IS NOT NULL AND given_up_on IS NOT NULL"
    )
    op.create_check_constraint(
        op.f(_CHECK),
        _TABLE,
        "(expense_id IS NULL AND amount IS NOT NULL AND amount > 0)"
        " OR (expense_id IS NOT NULL AND amount IS NULL AND NOT monthly"
        " AND settled_on IS NULL)",
    )
    op.drop_column(_TABLE, "given_up_on")
