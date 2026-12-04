"""finance imports keep the balance the bank informed

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-04 20:00:00

Undoing an import must bring the account's bank balance back to the one of the imports
left. Rows imported before this stay NULL (nothing to restore from). Downgrade drops the
columns.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "finance_imports", sa.Column("bank_balance", sa.Numeric(precision=20, scale=2))
    )
    op.add_column("finance_imports", sa.Column("bank_balance_date", sa.Date()))


def downgrade() -> None:
    op.drop_column("finance_imports", "bank_balance_date")
    op.drop_column("finance_imports", "bank_balance")
