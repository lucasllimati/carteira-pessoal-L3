"""the invoice a card purchase really fell into

Revision ID: 0104
Revises: 0103
Create Date: 2027-01-10 12:00:00

Near the closing day the bank may put a purchase in this invoice or in the next one. The app
goes by the closing day; the person can point to the neighbour invoice.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0104"
down_revision: str | None = "0103"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ENTRIES = "finance_transactions"
_CHECK = "ck_finance_transactions__invoice_month_first_day"


def upgrade() -> None:
    op.add_column(_ENTRIES, sa.Column("invoice_month", sa.Date(), nullable=True))
    op.create_check_constraint(
        op.f(_CHECK),
        _ENTRIES,
        "invoice_month IS NULL OR EXTRACT(DAY FROM invoice_month) = 1",
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_CHECK), _ENTRIES)
    op.drop_column(_ENTRIES, "invoice_month")
