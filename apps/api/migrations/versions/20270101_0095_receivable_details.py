"""receivables: notes, dates and the income that paid it

Revision ID: 0095
Revises: 0094
Create Date: 2027-01-01 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0095"
down_revision: str | None = "0094"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "finance_receivables"
_CHECK = "ck_finance_receivables__income_of_settled"
_FK = "fk_finance_receivables__user_id_income_id__finance_transactions"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("details", sa.LargeBinary(), nullable=True))
    op.add_column(_TABLE, sa.Column("lent_on", sa.Date(), nullable=True))
    op.add_column(_TABLE, sa.Column("due_on", sa.Date(), nullable=True))
    op.add_column(_TABLE, sa.Column("income_id", sa.Uuid(), nullable=True))
    op.create_check_constraint(
        op.f(_CHECK),
        _TABLE,
        "income_id IS NULL OR (settled_on IS NOT NULL AND expense_id IS NULL)",
    )
    op.create_foreign_key(
        op.f(_FK),
        _TABLE,
        "finance_transactions",
        ["user_id", "income_id"],
        ["user_id", "id"],
        ondelete="SET NULL (income_id)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_FK), _TABLE, type_="foreignkey")
    op.drop_constraint(op.f(_CHECK), _TABLE, type_="check")
    for column in ("income_id", "due_on", "lent_on", "details"):
        op.drop_column(_TABLE, column)
