"""how an entry was paid, when the person says it

Revision ID: 0114
Revises: 0113
Create Date: 2027-01-20 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0114"
down_revision: str | None = "0113"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "finance_transactions"
_CHECK = "ck_finance_transactions__paid_with_valid"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("paid_with", sa.String(8), nullable=True))
    op.create_check_constraint(
        op.f(_CHECK),
        _TABLE,
        "paid_with IS NULL OR paid_with IN "
        "('pix', 'transfer', 'boleto', 'debit', 'cash', 'fee')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_CHECK), _TABLE, type_="check")
    op.drop_column(_TABLE, "paid_with")
