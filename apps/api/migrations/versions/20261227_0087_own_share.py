"""own share: how much of a split expense belongs to the person

Revision ID: 0087
Revises: 0086
Create Date: 2026-12-27 00:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0087"
down_revision: str | None = "0086"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECK = "ck_finance_transactions__own_share_of_expense"


def upgrade() -> None:
    op.add_column("finance_transactions", sa.Column("own_share", sa.Numeric(20, 2), nullable=True))
    op.create_check_constraint(
        op.f(_CHECK),
        "finance_transactions",
        "own_share IS NULL OR (amount < 0 AND own_share >= 0 AND own_share < -amount)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_CHECK), "finance_transactions", type_="check")
    op.drop_column("finance_transactions", "own_share")
